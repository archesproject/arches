import type { ChainedCommands, Editor } from "@tiptap/core";

export interface ToolbarItem {
    // adds Tiptap commands to a chain
    command?: (chain: ChainedCommands) => ChainedCommands;
    isActive?: (editor: Editor) => boolean;
    isDisabled?: (editor: Editor) => boolean;
}

export interface ToolbarItemState {
    isDisabled: boolean;
    isActive: boolean | undefined;
}

export interface ToolbarOption {
    name: string;
    label: string;
    icon?: string;
}
