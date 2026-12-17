import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";

import { Editor } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import { Image } from "@tiptap/extension-image";
import { Subscript } from "@tiptap/extension-subscript";
import { Superscript } from "@tiptap/extension-superscript";
import { TableKit } from "@tiptap/extension-table";

import { TOOLBAR_ITEMS } from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/constants.ts";

import type { Ref, ShallowRef } from "vue";

import type {
    ToolbarItem,
    ToolbarItemState,
} from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/types.ts";

export interface RichTextEditorEmit {
    (event: "update:modelValue", value: string): void;
}

export interface UseTiptapEditorReturn {
    editor: Editor;
    state: ShallowRef<Record<string, ToolbarItemState>>;
    isEmpty: Ref<boolean>;
    isSourceMode: Ref<boolean>;
    source: Ref<string>;
    toggleSource: () => void;
    setSource: (html: string) => void;
}

export function useTiptapEditor(
    props: {
        modelValue: () => string;
        label: () => string;
    },
    emit: RichTextEditorEmit,
    contentElement: Readonly<Ref<HTMLDivElement | null>>,
): UseTiptapEditorReturn {
    const editor = new Editor({
        // the editor is mounted into the template when the component is mounted
        element: null,
        content: props.modelValue(),
        editorProps: { attributes: { "aria-label": props.label() } },
        extensions: [
            StarterKit.configure({
                link: {
                    openOnClick: false,
                    HTMLAttributes: { target: null, rel: null },
                },
                // don't add an empty paragraph to the end of saved content
                trailingNode: false,
            }),
            Image.configure({ inline: true, allowBase64: true }),
            TableKit,
            Subscript,
            Superscript,
        ],
    });

    // updated after every change to the editor's content or selection
    const state = shallowRef(getState());
    const isEmpty = ref(
        editor.isEmpty && editor.state.doc.firstChild!.isTextblock,
    );
    editor.on("transaction", () => {
        state.value = getState();
        isEmpty.value =
            editor.isEmpty && editor.state.doc.firstChild!.isTextblock;
    });

    // source mode enables html editing
    const isSourceMode = ref(false);
    const source = ref("");

    editor.on("update", () => emit("update:modelValue", getValue()));
    watch(props.modelValue, (value) => {
        if (value !== getValue()) {
            replaceContent(value, false);
            isSourceMode.value = false;
        }
    });

    onMounted(() => {
        editor.mount(contentElement.value!);
    });

    onBeforeUnmount(() => {
        editor.destroy();
    });

    function getValue(): string {
        return editor.isEmpty ? "" : editor.getHTML();
    }

    function replaceContent(html: string, emitUpdate: boolean): void {
        editor
            .chain()
            .command(({ tr }) => {
                tr.setMeta("addToHistory", false);
                return true;
            })
            .setContent(html, { emitUpdate })
            .run();
    }

    function isItemDisabled(item: ToolbarItem): boolean {
        if (item.isDisabled) {
            return item.isDisabled(editor);
        }
        if (item.command) {
            return !item.command(editor.can().chain()).run();
        }
        return false;
    }

    // get isDisabled and isActive for each item name
    function getState(): Record<string, ToolbarItemState> {
        return Object.fromEntries(
            Object.entries(TOOLBAR_ITEMS).map(([name, item]) => [
                name,
                {
                    isDisabled: isItemDisabled(item),
                    isActive: item.isActive?.(editor),
                },
            ]),
        );
    }

    function toggleSource(): void {
        if (!isSourceMode.value) {
            source.value = getValue();
        }
        isSourceMode.value = !isSourceMode.value;
    }

    function setSource(html: string): void {
        source.value = html;
        replaceContent(html, true);
    }

    return {
        editor,
        state,
        isEmpty,
        isSourceMode,
        source,
        toggleSource,
        setSource,
    };
}
