import { generateArchesURL } from "@/arches_vue_components/application/generate-arches-url.ts";

import type { ExternalDomainOption } from "@/arches_vue_components/datatypes/external-domain/types.ts";

const optionsCache = new Map<string, Promise<ExternalDomainOption[]>>();

async function requestExternalDomainOptions(
    datatype: string,
): Promise<ExternalDomainOption[]> {
    const response = await fetch(
        generateArchesURL("arches:api_external_domain_options", { datatype }),
    );
    if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.message || response.statusText);
    }
    return (await response.json()).options;
}

export function fetchExternalDomainOptions(
    datatype: string,
): Promise<ExternalDomainOption[]> {
    let options = optionsCache.get(datatype);
    if (!options) {
        options = requestExternalDomainOptions(datatype);
        options.catch(() => optionsCache.delete(datatype));
        optionsCache.set(datatype, options);
    }
    return options;
}
