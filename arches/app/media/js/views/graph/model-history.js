import $ from 'jquery';
import _ from 'underscore';
import ko from 'knockout';
import arches from 'arches';
import AlertViewModel from 'viewmodels/alert';
import JsonErrorAlertViewModel from 'viewmodels/alert-json';
import GraphPageView from 'views/graph/graph-page-view';
import data from 'views/graph/graph-publication-data';
import 'bindings/hover';


var viewModel = {
    loading: ko.observable(false),
    publishedUserData: ko.observable(data['user_ids_to_user_data']),
    graphPublicationIdFromDatabase: ko.observable(data['graph_publication_id']),
    graphPublicationId: ko.observable(data['graph_publication_id']),
    publishedGraphs: ko.observable(data['graphs_x_published_graphs']),
    graphPublicationResourceInstanceCount: ko.observable(data['graph_publication_id_to_resource_instance_count']),
    publicationIdsToNodeChanges: ko.observable({}),
    selectPublication: function(data) {viewModel.graphPublicationId(data['publicationid']);},
    showUpdatePublicationAlert: showUpdatePublicationAlert,
    showDeletePublicationAlert: showDeletePublicationAlert,
    showUpdateResourceDataAlert: showUpdateResourceDataAlert,
};

viewModel.nodeChanges = ko.pureComputed(function() {
    return viewModel.publicationIdsToNodeChanges()[viewModel.graphPublicationId()];
});

viewModel.graphPublicationId.subscribe(function(publicationId) {
    if (publicationId === viewModel.graphPublicationIdFromDatabase() || viewModel.publicationIdsToNodeChanges()[publicationId]) {
        return;
    }

    $.ajax({
        type: "GET",
        url: arches.urls.graph_node_changes(viewModel.graphid()),
        data: { publication_id: publicationId },
        success: function(nodeChanges) {
            viewModel.publicationIdsToNodeChanges({
                ...viewModel.publicationIdsToNodeChanges(),
                [publicationId]: nodeChanges,
            });
        },
    });
});

function showUpdatePublicationAlert() {
    viewModel.alert(new AlertViewModel(
        'ep-alert-blue',
        arches.translations.confirmGraphPublicationUpdate['title'],
        arches.translations.confirmGraphPublicationUpdate['text'],
        function(){/* cancel */},
        function(){
            viewModel.loading(true);

            $.ajax({
                type: "POST",
                url: arches.urls.update_published_graph.replace('//', '/' + viewModel.graphid() + '/'),
                data: JSON.stringify(viewModel.graphPublicationId()),
                success: function(_response) {
                    window.location.reload();
                },
                error: function(response) {
                    viewModel.loading(false);

                    viewModel.alert(new JsonErrorAlertViewModel(
                        'ep-alert-red',
                        response.responseJSON,
                        null,
                        function() {/* OK */}
                    ));
                },
            });
        },
    ));
}

function showDeletePublicationAlert() {
    viewModel.alert(new AlertViewModel(
        'ep-alert-red',
        arches.translations.confirmGraphPublicationDelete['title'],
        arches.translations.confirmGraphPublicationDelete['text'],
        function(){/* cancel */},
        function(){
            $.ajax({
                type: "DELETE",
                url: arches.urls.delete_published_graph.replace('//', '/' + viewModel.graphid() + '/'),
                data: JSON.stringify(viewModel.graphPublicationId()),
                success: function(_response) {
                    const alert = new AlertViewModel(
                        'ep-alert-blue',
                        arches.translations.graphPublicationDeleteSuccess['title'],
                        arches.translations.graphPublicationDeleteSuccess['text'],
                        null,
                        function(){/* OK */},
                    );

                    viewModel.alert(alert);

                    alert.active.subscribe(function() {
                        viewModel.graphPublicationId(viewModel.graphPublicationIdFromDatabase());
                        viewModel.publishedGraphs(_response);
                    });
                },
                error: function(response) {
                    viewModel.alert(new JsonErrorAlertViewModel(
                        'ep-alert-red',
                        response.responseJSON,
                        null,
                        function() {/* OK */}
                    ));
                },
            });
        },
    ));
}

function showUpdateResourceDataAlert() {
    viewModel.alert(new AlertViewModel(
        'ep-alert-red',
        arches.translations.confirmGraphResourceDataUpdate['title'],
        arches.translations.confirmGraphResourceDataUpdate['text'],
        function(){/* cancel */},
        function(){
            viewModel.loading(true);
            $.ajax({
                type: "POST",
                url: arches.urls.update_resource_instance_data(viewModel.graphid()),
                success: function(response) {
                    viewModel.loading(false);
                    viewModel.alert(new AlertViewModel(
                        'ep-alert-blue',
                        response['title'],
                        response['message'],
                        null,
                        function(){ window.location.reload(); },
                    ));
                },
                error: function(response) {
                    viewModel.loading(false);
                    viewModel.alert(new JsonErrorAlertViewModel(
                        'ep-alert-red',
                        response.responseJSON,
                        null,
                        function() {/* OK */}
                    ));
                },
            });
        },
    ));
}

export default new GraphPageView({
    viewModel: viewModel
});
