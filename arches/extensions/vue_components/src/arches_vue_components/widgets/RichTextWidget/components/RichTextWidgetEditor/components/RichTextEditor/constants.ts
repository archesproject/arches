import type { ToolbarItem } from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/types.ts";

// OpenVue's dialogs z index start at 1100. 
// OpenVue still needs to open popovers and menus above the maximised editor
export const MAXIMISED_Z_INDEX = 1200;

// toolbar contents matches the Knockout rich-text-editor component
export const TOOLBAR_ITEMS: Record<string, ToolbarItem> = {
    undo: { command: (chain) => chain.undo() },
    redo: { command: (chain) => chain.redo() },
    link: { isActive: (editor) => editor.isActive("link") },
    image: { isActive: (editor) => editor.isActive("image") },
    insertTable: {
        command: (chain) =>
            chain.insertTable({ rows: 3, cols: 3, withHeaderRow: false }),
    },
    addRowBefore: { command: (chain) => chain.addRowBefore() },
    addRowAfter: { command: (chain) => chain.addRowAfter() },
    deleteRow: { command: (chain) => chain.deleteRow() },
    addColumnBefore: { command: (chain) => chain.addColumnBefore() },
    addColumnAfter: { command: (chain) => chain.addColumnAfter() },
    deleteColumn: { command: (chain) => chain.deleteColumn() },
    toggleHeaderRow: { command: (chain) => chain.toggleHeaderRow() },
    deleteTable: { command: (chain) => chain.deleteTable() },
    horizontalRule: { command: (chain) => chain.setHorizontalRule() },
    bold: {
        command: (chain) => chain.toggleBold(),
        isActive: (editor) => editor.isActive("bold"),
    },
    italic: {
        command: (chain) => chain.toggleItalic(),
        isActive: (editor) => editor.isActive("italic"),
    },
    underline: {
        command: (chain) => chain.toggleUnderline(),
        isActive: (editor) => editor.isActive("underline"),
    },
    strike: {
        command: (chain) => chain.toggleStrike(),
        isActive: (editor) => editor.isActive("strike"),
    },
    subscript: {
        command: (chain) => chain.toggleSubscript(),
        isActive: (editor) => editor.isActive("subscript"),
    },
    superscript: {
        command: (chain) => chain.toggleSuperscript(),
        isActive: (editor) => editor.isActive("superscript"),
    },
    removeFormat: { command: (chain) => chain.unsetAllMarks().clearNodes() },
    orderedList: {
        command: (chain) => chain.toggleOrderedList(),
        isActive: (editor) => editor.isActive("orderedList"),
    },
    bulletList: {
        command: (chain) => chain.toggleBulletList(),
        isActive: (editor) => editor.isActive("bulletList"),
    },
    decreaseIndent: { command: (chain) => chain.liftListItem("listItem") },
    indent: { command: (chain) => chain.sinkListItem("listItem") },
    blockquote: {
        command: (chain) => chain.toggleBlockquote(),
        isActive: (editor) => editor.isActive("blockquote"),
    },
    paragraph: {
        command: (chain) => chain.setParagraph(),
        isActive: (editor) => editor.isActive("paragraph"),
    },
    heading1: {
        command: (chain) => chain.setHeading({ level: 1 }),
        isActive: (editor) => editor.isActive("heading", { level: 1 }),
    },
    heading2: {
        command: (chain) => chain.setHeading({ level: 2 }),
        isActive: (editor) => editor.isActive("heading", { level: 2 }),
    },
    heading3: {
        command: (chain) => chain.setHeading({ level: 3 }),
        isActive: (editor) => editor.isActive("heading", { level: 3 }),
    },
    heading4: {
        command: (chain) => chain.setHeading({ level: 4 }),
        isActive: (editor) => editor.isActive("heading", { level: 4 }),
    },
    heading5: {
        command: (chain) => chain.setHeading({ level: 5 }),
        isActive: (editor) => editor.isActive("heading", { level: 5 }),
    },
    heading6: {
        command: (chain) => chain.setHeading({ level: 6 }),
        isActive: (editor) => editor.isActive("heading", { level: 6 }),
    },
    codeBlock: {
        command: (chain) => chain.setCodeBlock(),
        isActive: (editor) => editor.isActive("codeBlock"),
    },
};
