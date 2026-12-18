<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useGettext } from "vue3-gettext";

import { useToast } from "openvue/usetoast";
import Button from "openvue/button";
import Dialog from "openvue/dialog";
import InputText from "openvue/inputtext";
import MultiSelect from "openvue/multiselect";
import ProgressSpinner from "openvue/progressspinner";
import ToggleSwitch from "openvue/toggleswitch";

import { sanitizeFilename } from "@/arches_controlled_lists/utils.ts";
import { exportList } from "@/arches_controlled_lists/api.ts";
import {
    DEFAULT_ERROR_TOAST_LIFE,
    ERROR,
} from "@/arches_controlled_lists/constants.ts";

import type { TreeNode } from "openvue/treenode";

const { $gettext } = useGettext();
const toast = useToast();

const props = defineProps<{
    lists: TreeNode[];
    initialSelectedListId?: string | null;
}>();

const emit = defineEmits<{
    (e: "exported"): void;
}>();

const visible = ref(true);
const loading = ref(false);
const listOptions = ref();
const selectedListIds = ref<string[]>([]);
const filename = ref();
const shouldExportSeparateFiles = ref(false);

const isExportingZip = computed(
    () => shouldExportSeparateFiles.value && selectedListIds.value.length > 1,
);

function extractLists() {
    listOptions.value = props.lists.map((node: TreeNode) => ({
        id: String(node.data.id),
        name: node.data.name,
    }));

    if (
        props.initialSelectedListId &&
        listOptions.value.some(
            (option: { id: string }) =>
                option.id === props.initialSelectedListId,
        )
    ) {
        selectedListIds.value = [props.initialSelectedListId];
    }
}

async function exportToSKOS() {
    loading.value = true;
    const file = await exportList(
        selectedListIds.value,
        isExportingZip.value,
    ).catch((error: Error) => {
        loading.value = false;
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Unable to export"),
            detail: error.message,
        });
    });
    if (file) {
        loading.value = false;
        const url = window.URL.createObjectURL(file.blob);
        const download = document.createElement("a");
        download.href = url;
        const inputFileName = filename.value ? filename.value : file.filename;
        const extension = isExportingZip.value ? ".zip" : ".xml";
        let downloadFileName = sanitizeFilename(inputFileName);
        if (!downloadFileName.endsWith(extension)) {
            downloadFileName = downloadFileName.concat(extension);
        }
        download.setAttribute("download", downloadFileName);
        document.body.appendChild(download);
        download.click();
        document.body.removeChild(download);
        emit("exported");
    }
}

onMounted(() => {
    extractLists();
});
</script>

<template>
    <Dialog
        v-model:visible="visible"
        position="center"
        :draggable="false"
        :header="$gettext('Export Controlled Lists')"
        :close-on-escape="true"
        :modal="true"
        :pt="{
            root: {
                style: {
                    minWidth: '50rem',
                    borderRadius: '0',
                },
            },
            header: {
                style: {
                    background: 'var(--p-navigation-header-color)',
                    color: 'var(--p-dialog-header-text-color)',
                    borderRadius: '0',
                },
            },
        }"
    >
        <template #default>
            <ProgressSpinner
                v-if="loading"
                style="display: flex"
            />
            <div
                v-else
                class="select-container"
            >
                <div class="field">
                    <label id="export-list-select">{{
                        $gettext("Select controlled list(s) to export")
                    }}</label>
                    <MultiSelect
                        v-model="selectedListIds"
                        :options="listOptions"
                        option-label="name"
                        option-value="id"
                        :placeholder="$gettext('Select list(s)')"
                        :filter="true"
                        :filter-placeholder="$gettext('Search lists...')"
                        :style="{ width: '100%' }"
                        :max-selected-labels="3"
                        :show-clear="true"
                        display="chip"
                        aria-labelledby="export-list-select"
                    />
                </div>
                <div
                    v-if="selectedListIds.length > 1"
                    class="separate-files-option"
                >
                    <ToggleSwitch
                        v-model="shouldExportSeparateFiles"
                        input-id="export-separate-files"
                    />
                    <label for="export-separate-files">{{
                        $gettext(
                            "Export each list as a separate file (downloads a .zip)",
                        )
                    }}</label>
                </div>
                <div class="field">
                    <label for="export-list-filename">{{
                        $gettext("Filename (optional)")
                    }}</label>
                    <InputText
                        id="export-list-filename"
                        v-model="filename"
                        type="text"
                        fluid
                        :placeholder="$gettext('e.g. my_controlled_lists')"
                        size="large"
                    />
                </div>
            </div>
        </template>
        <template #footer>
            <Button
                :label="$gettext('Cancel')"
                type="button"
                @click="visible = false"
            />
            <Button
                :label="$gettext('Export')"
                type="submit"
                :disabled="!selectedListIds.length"
                @click="exportToSKOS()"
            />
        </template>
    </Dialog>
</template>

<style scoped>
.select-container {
    display: flex;
    flex-direction: column;
    gap: 1.25rem;
    padding-block: 2rem;
    font-size: 1.5rem;
}

.select-container .field {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
}

.select-container .separate-files-option {
    display: flex;
    align-items: center;
    gap: 0.75rem;
}
</style>
