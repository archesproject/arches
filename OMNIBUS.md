# DO NOT MERGE: search performance omnibus

This branch puts every open search-performance PR together so you can run them the way they'll ship. **Don't merge it, don't open a PR from it, and don't push to it.** Review and merge the PRs listed at the bottom instead. It's a snapshot from 2026-12-14 and won't pick up later changes to those PRs.

## 1. Check out the omnibus in all three repos

The three branches only work together.

| repo                                  | branch                      | PRs in it                                |
| ------------------------------------- | --------------------------- | ---------------------------------------- |
| archesproject/arches                  | `cbyrd/search-perf-omnibus` | #13192, #13227                           |
| archesproject/arches-abac-permissions | `cbyrd/search-perf-omnibus` | #50                                      |
| archesproject/arches-search           | `cbyrd/search-perf-omnibus` | #305, #311, #312, #314, #315, #316, #317 |

In each repo:

```
git fetch origin
git switch cbyrd/search-perf-omnibus
```

## 2. Install

If all three are already installed in your environment in editable mode, skip this. Otherwise, for each repo:

```
pip install --no-deps -e <path to the repo>
```

Use `--no-deps`: core here still reports 8.2.0a30, while arches-search and arches-abac-permissions require 8.2.0a31. Without it, pip replaces your editable core with 8.2.0a31 from PyPI. None of the three adds a new dependency.

## 3. Settings

Use the default deny or ABAC permission framework. Default allow isn't supported: map tiles raise under it, as querysets already do. Tested with:

```python
PERMISSION_FRAMEWORK = "arches_abac_permission_framework.ArchesAbacPermissionFramework"
ELASTICSEARCH_ENABLED = False
```

## 4. Migrate

```
python manage.py migrate arches_search
```

This runs arches-search's 0029 to 0032. Core and ABAC have no migrations.

- 0030 creates Postgres' `unaccent` extension, so your database user must own the database. It also rebuilds the terms table's search vector and locks that table while it runs: 44 minutes on 135M term rows.
- 0031 fills a new `term_values` table, about 2.5 minutes on 135M term rows.
- 0029 and 0031 build indexes concurrently and aren't atomic. If one stops partway, run `migrate` again.

You don't need to reindex. The exception is a database whose search tables have never been built: run this once.

```
python manage.py arches_search reindex_database
```

## 5. Frontend and server

arches-search changes Vue and TypeScript files. Restart your project's `npm start` (or run `npm run build_development`), then restart `runserver`.

## What to try

Try each of these as admin, a user with grants, a resource owner, an ABAC rule user and anonymous. Results should match main, except that terms now match whole words in any language rather than text inside words (#311). Most things should be faster.

- Simple search: terms, facets, type-ahead suggestions, results that show before their counts.
- The search map: open it, draw and close a polygon, click the density squares.
- Advanced search: negations ("not equals", "not like"), sorting on multi-valued nodes.
- Report maps and resource layers, zoomed out (core's map tiles).

Known slow spots on a 2.9M-resource database:

- An advanced search combining a common value with "not like" can take 30 seconds or more, or hit the time limit.
- Type-ahead for a common fragment like "red" can take 30 seconds, or hit the time limit, for some restricted users.
- A map tile with a single geometry, for an ABAC user with an area rule, takes about 0.27 seconds (it was 0.01).

## Going back

Before switching arches-search back to main, undo its migrations. 0030 rebuilds the vector again, with the same lock.

```
python manage.py migrate arches_search 0028
```

Then switch all three repos back and rebuild the frontend.

## The PRs

- archesproject/arches#13192: de-duplicates permitted resource ids so queries plan for their real size
- archesproject/arches#13227: map tiles check permissions in the database
- archesproject/arches-abac-permissions#50: reads rule matches as ids and checks lifecycle rules per row
- archesproject/arches-search#305: rekeys term composites, drops unused search indexes, adds statistics
- archesproject/arches-search#311: one query per search, terms matched once, word matching in any language
- archesproject/arches-search#312: node sorts list each resource once
- archesproject/arches-search#314: faster negated advanced search clauses
- archesproject/arches-search#315: suggestions come from a table of distinct values
- archesproject/arches-search#316: results show before their counts, and searches that run too long stop
- archesproject/arches-search#317: each map tile is drawn from the resources it holds, with dense areas shown as squares

Found a problem? Comment on the PR that owns the change.
