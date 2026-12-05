import posixpath

from osgeo import ogr
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsConnectionsRootItem,
    QgsDataCollectionItem,
    QgsDataItem,
    QgsDataItemProvider,
    QgsLayerItem,
    QgsMessageLog,
    QgsProject,
)
from qgis.gui import QgsDataItemGuiProvider
from qgis.PyQt.QtWidgets import QAction, QDialog, QMessageBox
from qgis.utils import iface

from geovcs.src.constant import PROVIDER_KEY
from geovcs.src.form import (
    GeoVCSDialogConnectionCreate,
    GeoVCSDialogConnectionEdit,
    GeoVCSDialogHistory,
    GeoVCSDialogSaveProject,
)
from geovcs.src.model import (
    GeoVCSConnection,
    GeoVCSConnectionManager,
    GeoVCSLayer,
)
from geovcs.src.project_storage import project_name_from_uri, project_uri
from geovcs.src.util import (
    busy_cursor,
    get_logo,
    refresh_geovcs_projects,
    refresh_geovcs_save_action,
    refresh_version_manager_dock,
)


class GeoVCSLayerItem(QgsLayerItem):
    def __init__(self, parent: QgsDataItem, geovcs_layer: GeoVCSLayer):
        self.geovcs_layer: GeoVCSLayer = geovcs_layer
        super().__init__(
            parent,
            geovcs_layer.name,
            geovcs_layer.path,
            geovcs_layer.uri,
            geovcs_layer.layer_type,
            geovcs_layer.provider_key,
        )
        self.setCapabilitiesV2(Qgis.BrowserItemCapability.NoCapabilities)
        self.setState(Qgis.BrowserItemState.Populated)

    def hasChildren(self):
        return False

    def _ogr_geometry_type_to_qgis_browser_layer_type(
        self,
        ogr_geometry_type,
    ) -> Qgis.BrowserLayerType:
        if ogr_geometry_type in (
            ogr.wkbPoint,
            ogr.wkbPoint25D,
            ogr.wkbMultiPoint,
            ogr.wkbMultiPoint25D,
        ):
            return Qgis.BrowserLayerType.Point
        elif ogr_geometry_type in (
            ogr.wkbLineString,
            ogr.wkbLineString25D,
            ogr.wkbMultiLineString,
            ogr.wkbMultiLineString25D,
        ):
            return Qgis.BrowserLayerType.Line
        elif ogr_geometry_type in (
            ogr.wkbPolygon,
            ogr.wkbPolygon25D,
            ogr.wkbMultiPolygon,
            ogr.wkbMultiPolygon25D,
        ):
            return Qgis.BrowserLayerType.Polygon
        elif ogr_geometry_type == ogr.wkbNone:
            return Qgis.BrowserLayerType.Table
        else:
            return Qgis.BrowserLayerType.NoType


class GeoVCSLayerGroupItem(QgsDataCollectionItem):
    def __init__(self, parent: QgsDataItem, path: str):
        super().__init__(parent, "Layers", path, PROVIDER_KEY)
        self.setToolTip("Layers stored in GeoVCS.")
        self.setCapabilitiesV2(Qgis.BrowserItemCapability.Fertile)
        self.setIcon(QgsApplication.getThemeIcon("/dbmanager.svg"))

    def refresh(self, children: list[QgsDataItem] | None = None) -> None:
        # A branch checkout changes every layer URI while the layer paths stay
        # the same. Drop the existing children first so the browser does not
        # reuse QgsLayerItems that still point at the previous branch.
        self.depopulate()
        return super().refresh()

    def createChildren(self) -> list[GeoVCSLayerItem]:  # type: ignore
        self.setState(Qgis.BrowserItemState.Populating)
        items: list[GeoVCSLayerItem] = []

        try:
            manager = GeoVCSConnectionManager()
            if not manager.is_connected:
                self.setState(Qgis.BrowserItemState.Populated)
                return []

            # ``get_layers`` yields plain snapshots; the underlying OGR layer
            # objects stay owned by the dataset and are never leaked here.
            for layer in manager.get_layers():
                item = GeoVCSLayerItem(
                    self,
                    GeoVCSLayer(
                        posixpath.join(self.path(), layer.name),
                        layer.name,
                        layer.geometry_column,
                        layer.key_column,
                        layer.geometry_type,
                    ),
                )

                items.append(item)
                QgsMessageLog.logMessage(
                    f"Layer '{item.geovcs_layer.name}' of type "
                    f"'{item.geovcs_layer.layer_type.name}' loaded from "
                    f"'{item.geovcs_layer.uri}'",
                    "GeoVCS",
                    Qgis.MessageLevel.Success,
                )
        except Exception as exception:  # noqa: BLE001 - browser must not crash
            QgsMessageLog.logMessage(
                f"Unable to list GeoVCS layers: {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            try:
                iface.messageBar().pushMessage(
                    "GeoVCS - Unable to Load Layers",
                    f"{type(exception).__name__}: {exception}",
                    Qgis.MessageLevel.Critical,
                    10,
                )
            except Exception:  # noqa: BLE001 - iface may be unavailable
                pass
            items = []

        self.setState(Qgis.BrowserItemState.Populated)
        return items


class GeoVCSProjectItem(QgsDataItem):
    def __init__(self, parent: QgsDataItem, name: str, path: str):
        super().__init__(Qgis.BrowserItemType.Project, parent, name, path, PROVIDER_KEY)

        self.project_name: str = name

        self.setIcon(QgsApplication.getThemeIcon("/mIconQgsProjectFile.svg"))

        self.setCapabilitiesV2(Qgis.BrowserItemCapability.NoCapabilities)
        self.setState(Qgis.BrowserItemState.Populated)

    def hasChildren(self):
        return False


class GeoVCSProjectGroupItem(QgsDataCollectionItem):
    def __init__(self, parent: QgsDataItem, path: str):
        super().__init__(parent, "Projects", path, PROVIDER_KEY)
        self.setCapabilitiesV2(
            Qgis.BrowserItemCapability.Fertile | Qgis.BrowserItemCapability.Fast
        )
        self._update_icon()

    def _update_icon(self) -> None:
        manager = GeoVCSConnectionManager()
        has_table = False
        if manager.is_connected:
            try:
                has_table = manager.has_qgis_projects_table()
            except Exception:  # noqa: BLE001 - icon state is best effort
                has_table = False

        if has_table:
            self.setIcon(QgsApplication.getThemeIcon("/mIconFolderProject.svg"))
            self.setToolTip("QGIS projects stored in GeoVCS.")
        else:
            self.setIcon(QgsApplication.getThemeIcon("/mIconWarning.svg"))
            self.setToolTip(
                "The projects table does not exist. Use the context menu to create it."
            )

    def refresh(self, children: list[QgsDataItem] | None = None) -> None:
        # Projects are stored in the database and may have been created,
        # renamed or removed outside the browser. Rebuild the children
        # synchronously so a save is reflected immediately instead of relying
        # on an asynchronous browser population that can finish out of order.
        self._update_icon()
        self.depopulate()
        return super().refresh(self.createChildren())

    def createChildren(self) -> list[QgsDataItem]:  # type: ignore
        self.setState(Qgis.BrowserItemState.Populating)
        self._update_icon()

        items: list[GeoVCSProjectItem] = []
        try:
            manager = GeoVCSConnectionManager()
            if manager.is_connected and manager.has_qgis_projects_table():
                for project_name in manager.get_qgis_projects():
                    items.append(
                        GeoVCSProjectItem(
                            self,
                            project_name,
                            posixpath.join(self.path(), project_name),
                        )
                    )
        except Exception as exception:  # noqa: BLE001 - browser must not crash
            QgsMessageLog.logMessage(
                f"Unable to list GeoVCS projects: {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            items = []

        self.setState(Qgis.BrowserItemState.Populated)
        return items


class GeoVCSConnectionsRootItem(QgsConnectionsRootItem):
    def __init__(self, parent):
        super().__init__(parent, PROVIDER_KEY, f"/{PROVIDER_KEY}", PROVIDER_KEY)
        self.setCapabilitiesV2(
            Qgis.BrowserItemCapability.Fertile | Qgis.BrowserItemCapability.Fast
        )
        self._update_name()

    def _connection_label(self) -> str:
        manager = GeoVCSConnectionManager()
        if manager.is_connected:
            return f"GeoVCS at {manager.username}@{manager.database}/{manager.branch}"
        return "GeoVCS"

    def update_label(self) -> None:
        """Update the displayed connection/branch label only.

        Unlike ``_update_name`` this does not touch the item state and
        therefore never triggers a repopulation of the root item.
        """
        self.setName(self._connection_label())

    def _update_name(self):
        self.setName(self._connection_label())
        if GeoVCSConnectionManager().is_connected:
            self.setState(Qgis.BrowserItemState.NotPopulated)
        else:
            self.setState(Qgis.BrowserItemState.Populated)

    def icon(self):
        return get_logo()

    def hasChildren(self):
        return GeoVCSConnectionManager().is_connected

    def refresh(self, children: list[QgsDataItem] | None = None) -> None:
        # The displayed name embeds the active branch, so refresh it before
        # asking the browser model to rebuild the children.
        self._update_name()
        return super().refresh()

    def depopulate(self) -> None:
        return super().depopulate()

    def createChildren(self) -> list[QgsDataItem]:  # type: ignore
        self._update_name()

        if not GeoVCSConnectionManager().is_connected:
            self.setState(Qgis.BrowserItemState.Populated)
            return []

        self.setState(Qgis.BrowserItemState.Populating)

        group_layers_path = posixpath.join(self.path(), "layers")
        group_layers_item = GeoVCSLayerGroupItem(self, group_layers_path)

        group_projects_path = posixpath.join(self.path(), "projects")
        group_projects_item = GeoVCSProjectGroupItem(self, group_projects_path)

        self.setState(Qgis.BrowserItemState.Populated)

        return [group_layers_item, group_projects_item]


class GeoVCSDataItemProvider(QgsDataItemProvider):
    def name(self):
        return "GeoVCS"

    def capabilities(self):  # type: ignore
        return Qgis.DataItemProviderCapability.Databases

    def createDataItem(self, path, parentItem):
        if not parentItem:
            return GeoVCSConnectionsRootItem(parentItem)
        return None


class GeoVCSDataItemGuiProvider(QgsDataItemGuiProvider):
    def name(self):
        return "GeoVCS"

    def handleDoubleClick(self, item, context):
        if isinstance(item, GeoVCSProjectItem):
            self._open_project(item)
            return True
        return False

    def populateContextMenu(self, item, menu, selectedItems, context):
        if menu is None:
            return

        if isinstance(item, GeoVCSConnectionsRootItem):
            if not GeoVCSConnectionManager().is_connected:
                action_connect = QAction(
                    QgsApplication.getThemeIcon("/repositoryConnected.svg"),
                    "Connect...",
                    menu,
                )
                action_connect.triggered.connect(lambda: self._manage_connection(item))
                menu.addAction(action_connect)

            if GeoVCSConnectionManager().is_connected:
                action_edit = QAction(
                    QgsApplication.getThemeIcon("/mActionToggleEditing.svg"),
                    "Edit...",
                    menu,
                )
                action_edit.triggered.connect(lambda: self._manage_connection(item))
                menu.addAction(action_edit)

                action_refresh = QAction(
                    QgsApplication.getThemeIcon("/mActionRefresh.svg"),
                    "Refresh",
                    menu,
                )
                action_refresh.triggered.connect(lambda: self._refresh(item))
                menu.addAction(action_refresh)

                action_history = QAction(
                    QgsApplication.getThemeIcon("/mIconQueryHistory.svg"),
                    "History...",
                    menu,
                )
                action_history.triggered.connect(lambda: self._history(item))
                menu.addAction(action_history)

                action_disconnect = QAction(
                    QgsApplication.getThemeIcon("/mActionRemove.svg"),
                    "Disconnect",
                    menu,
                )
                action_disconnect.triggered.connect(lambda: self._disconnect(item))
                menu.addAction(action_disconnect)

        if isinstance(item, GeoVCSProjectItem):
            action_rename = QAction(
                QgsApplication.getThemeIcon("/mActionToggleEditing.svg"),
                "Rename...",
                menu,
            )
            action_rename.triggered.connect(lambda: self._rename_project(item))
            menu.addAction(action_rename)

            action_delete = QAction(
                QgsApplication.getThemeIcon("/mActionRemove.svg"),
                "Delete",
                menu,
            )
            action_delete.triggered.connect(lambda: self._delete_project(item))
            menu.addAction(action_delete)

        if isinstance(item, GeoVCSProjectGroupItem) and (
            GeoVCSConnectionManager().is_connected
            and not self._has_qgis_projects_table()
        ):
            action_create_projects = QAction(
                QgsApplication.getThemeIcon("/mActionAdd.svg"),
                "Create QGIS Projects Table",
                menu,
            )
            action_create_projects.triggered.connect(
                lambda: self._create_qgis_projects_table(item)
            )
            menu.addAction(action_create_projects)

    def _refresh(self, item: GeoVCSConnectionsRootItem):
        item.refresh()
        refresh_geovcs_save_action()

    @staticmethod
    def _has_qgis_projects_table() -> bool:
        manager = GeoVCSConnectionManager()
        if not manager.is_connected:
            return False
        try:
            return manager.has_qgis_projects_table()
        except Exception:  # noqa: BLE001 - menu building is best effort
            return False

    def _create_qgis_projects_table(self, item: QgsDataItem):
        manager = GeoVCSConnectionManager()
        try:
            with busy_cursor():
                manager.create_qgis_projects_table()

            # Reload the Projects group so it immediately runs scenario 2 and
            # lists any projects already present in the new table.
            item.depopulate()
            item.refresh()
            refresh_geovcs_save_action()
        except Exception as exception:  # noqa: BLE001 - surfaced to the user
            QgsMessageLog.logMessage(
                f"Unable to create the QGIS projects table: {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            QMessageBox.critical(
                None,
                "GeoVCS - Table Creation Failed",
                f"Could not create the QGIS projects table:\n\n{exception}",
            )
            return

        try:
            iface.messageBar().pushMessage(  # type: ignore
                "GeoVCS - Projects Ready",
                "The QGIS projects table and its audit triggers were created successfully.",
                Qgis.MessageLevel.Success,
            )
        except Exception:  # noqa: BLE001 - iface may be unavailable
            pass

    @staticmethod
    def _project_dialog_parent():
        return iface.mainWindow() if iface is not None else None

    def _report_project_error(self, title: str, exception: Exception) -> None:
        message = f"{type(exception).__name__}: {exception}"
        QgsMessageLog.logMessage(message, "GeoVCS", Qgis.MessageLevel.Critical)
        QMessageBox.critical(
            self._project_dialog_parent(),
            f"GeoVCS - {title}",
            f"Could not complete the operation:\n\n{message}",
        )

    def _rename_project(self, item: GeoVCSProjectItem):
        manager = GeoVCSConnectionManager()
        parent = self._project_dialog_parent()
        old_name = item.project_name

        if not manager.is_connected:
            QMessageBox.warning(
                parent,
                "GeoVCS - Rename Project",
                "Connect to a GeoVCS database before renaming a project.",
            )
            return

        new_name, ok = GeoVCSDialogSaveProject.execute(
            old_name,
            parent,
            window_title="GeoVCS - Rename Project",
        )
        if not ok or not new_name:
            return

        new_name = new_name.strip()
        if new_name == old_name:
            return

        try:
            existing_projects = set(manager.get_qgis_projects())
        except Exception as exception:  # noqa: BLE001 - surfaced to the user
            self._report_project_error("Rename Project Failed", exception)
            return

        if new_name in existing_projects:
            QMessageBox.warning(
                parent,
                "GeoVCS - Rename Project",
                f"A project named '{new_name}' already exists in GeoVCS. "
                "Choose another name.",
            )
            return

        try:
            with busy_cursor():
                manager.rename_qgis_project(old_name, new_name)
        except Exception as exception:  # noqa: BLE001 - surfaced to the user
            self._report_project_error("Rename Project Failed", exception)
            return

        if project_name_from_uri(QgsProject.instance().fileName()) == old_name:
            QgsProject.instance().setFileName(project_uri(new_name))

        refresh_geovcs_projects()
        refresh_geovcs_save_action()
        iface.messageBar().pushMessage(  # type: ignore
            "GeoVCS - Project Renamed",
            f"Project '{old_name}' was renamed to '{new_name}'.",
            Qgis.MessageLevel.Success,
        )

    def _delete_project(self, item: GeoVCSProjectItem):
        manager = GeoVCSConnectionManager()
        parent = self._project_dialog_parent()

        if not manager.is_connected:
            QMessageBox.warning(
                parent,
                "GeoVCS - Delete Project",
                "Connect to a GeoVCS database before deleting a project.",
            )
            return

        name = item.project_name
        answer = QMessageBox.question(
            parent,
            "GeoVCS - Delete Project",
            f"Are you sure you want to permanently delete project '{name}'?\n\n"
            "This action cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            with busy_cursor():
                manager.delete_qgis_project(name)
        except Exception as exception:  # noqa: BLE001 - surfaced to the user
            self._report_project_error("Delete Project Failed", exception)
            return

        if project_name_from_uri(QgsProject.instance().fileName()) == name:
            # The open project no longer exists in the database. Treat it as a
            # local, unsaved project so it can be saved again if desired.
            QgsProject.instance().setFileName("")

        refresh_geovcs_projects()
        refresh_geovcs_save_action()
        iface.messageBar().pushMessage(  # type: ignore
            "GeoVCS - Project Deleted",
            f"Project '{name}' was deleted from GeoVCS.",
            Qgis.MessageLevel.Success,
        )

    @staticmethod
    def _notify_project(title: str, message: str) -> None:
        try:
            iface.messageBar().pushMessage(  # type: ignore
                title,
                message,
                Qgis.MessageLevel.Success,
            )
        except Exception:  # noqa: BLE001 - iface may be unavailable
            pass

    def _open_project(self, item: GeoVCSProjectItem):
        if not GeoVCSConnectionManager().is_connected:
            QMessageBox.warning(
                None,
                "GeoVCS - Open Project",
                "Connect to a GeoVCS database before opening a project.",
            )
            return

        uri = project_uri(item.project_name)
        try:
            with busy_cursor():
                opened = (
                    iface.addProject(uri)
                    if iface is not None
                    else QgsProject.instance().read(uri)
                )
        except Exception as exception:  # noqa: BLE001 - surfaced to the user
            QgsMessageLog.logMessage(
                f"Unable to open GeoVCS project '{item.project_name}': {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            QMessageBox.critical(
                None,
                "GeoVCS - Open Project Failed",
                f"Could not open project '{item.project_name}':\n\n{exception}",
            )
            return

        if not opened:
            QMessageBox.critical(
                None,
                "GeoVCS - Open Project Failed",
                f"Could not open project '{item.project_name}'.",
            )
            return

        refresh_geovcs_save_action()

    @staticmethod
    def _refresh_version_manager():
        """Ask any open Version Manager dock to reload after connect/disconnect."""
        refresh_version_manager_dock()

    def _manage_connection(self, item: GeoVCSConnectionsRootItem):
        manager = GeoVCSConnectionManager()
        was_connected = manager.is_connected

        if was_connected:
            current = GeoVCSConnection(
                host=manager.host or "",
                port=manager.port or "",
                database=manager.database or "",
                branch=manager.branch or "",
                auth_config_id=manager.auth_config_id or "",
            )
            connection, ok = GeoVCSDialogConnectionEdit.execute_for(current)
        else:
            connection, ok = GeoVCSDialogConnectionCreate.execute()

        if not ok or not connection:
            return

        try:
            manager.connect(connection)
        except Exception as exception:  # noqa: BLE001 - surfaced to the user
            QgsMessageLog.logMessage(
                f"Database connection failed: {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            try:
                iface.messageBar().pushMessage(
                    "GeoVCS - Connection Failed",
                    f"{type(exception).__name__}: {exception}",
                    Qgis.MessageLevel.Critical,
                    10,
                )
            except Exception:  # noqa: BLE001 - iface may be unavailable
                pass
            item.refresh()
            return

        try:
            iface.messageBar().pushMessage(  # type: ignore
                "GeoVCS - Connection Updated"
                if was_connected
                else "GeoVCS - Connection Created",
                f"Database connection '{connection.connection_string}' "
                f"{'updated' if was_connected else 'created'} successfully.",
                Qgis.MessageLevel.Success,
            )
        except Exception:  # noqa: BLE001 - iface may be unavailable
            pass
        item.refresh()
        refresh_geovcs_save_action()
        self._refresh_version_manager()

    def _disconnect(self, item: GeoVCSConnectionsRootItem):
        try:
            GeoVCSConnectionManager().disconnect()
        except Exception as exception:  # noqa: BLE001 - surfaced to the user
            QgsMessageLog.logMessage(
                f"Failed to disconnect: {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            return

        try:
            iface.messageBar().pushMessage(  # type: ignore
                "GeoVCS - Disconnected",
                "Database disconnected successfully.",
                Qgis.MessageLevel.Success,
            )
        except Exception:  # noqa: BLE001 - iface may be unavailable
            pass
        item.depopulate()
        item.refresh()
        refresh_geovcs_save_action()
        self._refresh_version_manager()

    def _history(self, item: GeoVCSConnectionsRootItem):
        dialog = GeoVCSDialogHistory()
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
        finally:
            dialog.deleteLater()
        item.refresh()
