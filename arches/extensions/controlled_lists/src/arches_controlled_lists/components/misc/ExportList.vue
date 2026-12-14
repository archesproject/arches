<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useGettext } from "vue3-gettext";

import { useToast } from "openvue/usetoast";
import Button from "openvue/button";
import Dialog from "openvue/dialog";
import InputText from "openvue/inputtext";
import MultiSelect from "openvue/multiselect";
import ProgressSpinner from "openvue/progressspinner";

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
    const file = await exportList(selectedListIds.value).catch(
        (error: Error) => {
            loading.value = false;
            toast.add({
                severity: ERROR,
                life: DEFAULT_ERROR_TOAST_LIFE,
                summary: $gettext("Unable to export"),
                detail: error.message,
            });
        },
    );
    if (file) {
        loading.value = false;
        const url = window.URL.createObjectURL(
            new Blob([file.blob], { type: "application/xml" }),
        );
        const download = document.createElement("a");
        download.href = url;
        const inputFileName = filename.value ? filename.value : file.filename;
        let downloadFileName = sanitizeFilename(inputFileName);
        if (!downloadFileName.endsWith(".xml")) {
            downloadFileName = downloadFileName.concat(".xml");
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
                <label
                    id="export-list-filename"
                    style="margin-top: 1rem"
                    >{{ $gettext("Filename (optional)") }}</label
                >
                <InputText
                    id="export-list-filename"
                    v-model="filename"
                    type="text"
                    fluid
                    :placeholder="$gettext('app name_controlled_lists')"
                    size="large"
                />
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
    padding: 2rem 0;
    font-size: 1.3rem;
}
</style>
