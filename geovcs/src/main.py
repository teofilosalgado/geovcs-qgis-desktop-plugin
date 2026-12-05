from qgis.core import Qgis, QgsApplication, QgsMessageLog, QgsProject
from qgis.gui import QgisInterface, QgsGui
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QAction, QMessageBox, QToolBar

from geovcs.src.browser import GeoVCSDataItemGuiProvider, GeoVCSDataItemProvider
from geovcs.src.form import GeoVCSDialogSaveProject
from geovcs.src.form.dock_version_manager import GeoVCSDockVersionManagerDock
from geovcs.src.model import GeoVCSConnectionManager
from geovcs.src.project_storage import (
    GeoVCSProjectStorage,
    is_geovcs_project_open,
    project_uri,
)
from geovcs.src.util import (
    busy_cursor,
    get_logo,
    refresh_geovcs_browser,
    refresh_geovcs_save_action,
)


class GeoVCS:
    def __init__(self, iface: QgisInterface):
        self.iface = iface
        self.toolbar: QToolBar | None = None
        self.action_show_dock: QAction | None = None
        self.action_save_project: QAction | None = None

        self.data_item_provider: GeoVCSDataItemProvider | None = None
        self.data_item_gui_provider: GeoVCSDataItemGuiProvider | None = None
        self.dock_version_manager: GeoVCSDockVersionManagerDock | None = None
        self.project_storage: GeoVCSProjectStorage | None = None

    def initGui(self):
        # The connection manager is a process-wide singleton, so after a
        # disable/enable cycle it already exists but its datasource was closed
        # during unload. Restore the saved connection explicitly.
        try:
            GeoVCSConnectionManager().restore()
        except Exception:  # noqa: BLE001 - plugin must still load
            pass

        # Register the GeoVCS project storage before any project can be read,
        # so QGIS routes ``geovcs:<name>`` URIs to the database backend.
        try:
            self.project_storage = GeoVCSProjectStorage()
            QgsApplication.projectStorageRegistry().registerProjectStorage(
                self.project_storage
            )
        except Exception:  # noqa: BLE001 - plugin must still load
            self.project_storage = None

        self.toolbar = self.iface.addToolBar("GeoVCS")
        if self.toolbar:
            self.toolbar.setObjectName("GeoVCS")

        self.data_item_provider = GeoVCSDataItemProvider()
        QgsApplication.dataItemProviderRegistry().addProvider(self.data_item_provider)  # type: ignore

        self.data_item_gui_provider = GeoVCSDataItemGuiProvider()
        QgsGui.dataItemGuiProviderRegistry().addProvider(self.data_item_gui_provider)  # type: ignore

        self.dock_version_manager = GeoVCSDockVersionManagerDock()
        self.dock_version_manager.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        self.iface.addDockWidget(
            Qt.DockWidgetArea.RightDockWidgetArea, self.dock_version_manager
        )

        # Setup action_show_dock
        self.action_show_dock = self.dock_version_manager.toggleViewAction()
        if self.action_show_dock and self.toolbar:
            self.action_show_dock.setObjectName("GeoVCSShowDockAction")
            self.action_show_dock.setText("Version Manager")
            self.action_show_dock.setToolTip(
                "Toggle GeoVCS Version Manager dock visibility"
            )
            self.action_show_dock.setIcon(
                QgsApplication.getThemeIcon("/dependencies.svg")
            )
            self.toolbar.addAction(self.action_show_dock)
            self.iface.addPluginToMenu("&GeoVCS", self.action_show_dock)

        # Setup action_save_project
        self.action_save_project = QAction(
            QgsApplication.getThemeIcon("/mActionSharingExport.svg"),
            "Save Project to GeoVCS...",
            self.iface.mainWindow(),
        )
        if self.action_save_project:
            self.action_save_project.setObjectName("GeoVCSSaveProjectAction")
            self.action_save_project.setToolTip(
                "Save the current project to the GeoVCS database."
            )
            self.action_save_project.triggered.connect(
                self._save_project_to_geovcs
            )
            if self.toolbar:
                self.toolbar.addAction(self.action_save_project)
            self.iface.addPluginToMenu("&GeoVCS", self.action_save_project)

        # Keep the save action in sync when projects are opened, created or
        # closed through the native QGIS workflows.
        try:
            QgsProject.instance().fileNameChanged.connect(
                self._on_project_file_name_changed
            )
        except Exception:  # noqa: BLE001 - plugin must still load
            pass

        refresh_geovcs_save_action()

        # Setup plugin menu
        plugin_menu = self.iface.pluginMenu()
        if plugin_menu:
            for action in plugin_menu.actions():
                if action.text() != "&GeoVCS":
                    continue
                action.setIcon(get_logo())

    def _on_project_file_name_changed(self):
        refresh_geovcs_save_action()

    def _can_save_project_to_geovcs(self) -> bool:
        if is_geovcs_project_open():
            return False

        manager = GeoVCSConnectionManager()
        if not manager.is_connected:
            return False

        try:
            return manager.has_qgis_projects_table()
        except Exception:  # noqa: BLE001 - action state is best effort
            return False

    def _default_project_name(self) -> str:
        project = QgsProject.instance()

        title = (project.title() or "").strip()
        if title:
            return title

        base_name = (project.baseName() or "").strip()
        if base_name:
            return base_name

        return "Untitled Project"

    def _save_project_to_geovcs(self):
        parent = self.iface.mainWindow()
        manager = GeoVCSConnectionManager()

        if not self._can_save_project_to_geovcs():
            refresh_geovcs_save_action()
            QMessageBox.warning(
                parent,
                "GeoVCS - Save Project",
                "Connect to a GeoVCS database with a projects table before "
                "saving a project.",
            )
            return

        initial_name = self._default_project_name()

        while True:
            name, ok = GeoVCSDialogSaveProject.execute(initial_name, parent)
            if not ok or not name:
                return

            name = name.strip()
            try:
                existing_projects = set(manager.get_qgis_projects())
            except Exception as exception:  # noqa: BLE001 - surfaced to the user
                self._report_project_save_error(exception)
                return

            if name in existing_projects:
                answer = QMessageBox.question(
                    parent,
                    "GeoVCS - Overwrite Project",
                    f"A project named '{name}' already exists in GeoVCS.\n\n"
                    "Do you want to overwrite it?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    initial_name = name
                    continue

            target_uri = project_uri(name)
            previous_file_name = QgsProject.instance().fileName()
            error = None
            try:
                with busy_cursor():
                    saved = QgsProject.instance().write(target_uri)
            except Exception as exception:  # noqa: BLE001 - surfaced to the user
                saved = False
                error = exception

            if not saved:
                if QgsProject.instance().fileName() != previous_file_name:
                    QgsProject.instance().setFileName(previous_file_name)
                if error is not None:
                    self._report_project_save_error(error)
                else:
                    QMessageBox.critical(
                        parent,
                        "GeoVCS - Save Project Failed",
                        f"Could not save project '{name}' to GeoVCS.",
                    )
                return

            # Make the GeoVCS project the one currently open. This lets the
            # user upload a local project and keep working from the database
            # copy without having to reopen it manually.
            if QgsProject.instance().fileName() != target_uri:
                QgsProject.instance().setFileName(target_uri)

            refresh_geovcs_save_action()
            refresh_geovcs_browser()
            try:
                self.iface.messageBar().pushMessage(
                    "GeoVCS - Project Saved",
                    f"Project '{name}' was saved to GeoVCS successfully.",
                    Qgis.MessageLevel.Success,
                )
            except Exception:  # noqa: BLE001 - notifications are best effort
                pass
            return

    def _report_project_save_error(self, exception: Exception):
        message = f"{type(exception).__name__}: {exception}"
        QgsMessageLog.logMessage(message, "GeoVCS", Qgis.MessageLevel.Critical)
        QMessageBox.critical(
            self.iface.mainWindow(),
            "GeoVCS - Save Project Failed",
            f"Could not save the project to GeoVCS:\n\n{message}",
        )

    def unload(self):
        main_window = self.iface.mainWindow()
        data_item_provider_registry = QgsApplication.dataItemProviderRegistry()
        data_item_gui_provider_registry = QgsGui.dataItemGuiProviderRegistry()

        try:
            QgsProject.instance().fileNameChanged.disconnect(
                self._on_project_file_name_changed
            )
        except Exception:  # noqa: BLE001 - unloading must always finish
            pass

        if self.action_save_project:
            self.iface.removePluginMenu("&GeoVCS", self.action_save_project)
            if self.toolbar:
                self.toolbar.removeAction(self.action_save_project)
            self.action_save_project.deleteLater()
            self.action_save_project = None

        if self.action_show_dock:
            self.iface.removePluginMenu("&GeoVCS", self.action_show_dock)
        if self.toolbar and main_window:
            if self.action_show_dock:
                self.toolbar.removeAction(self.action_show_dock)
            main_window.removeToolBar(self.toolbar)
            self.toolbar = None

        if self.dock_version_manager:
            self.iface.removeDockWidget(self.dock_version_manager)
            self.dock_version_manager.deleteLater()
            self.dock_version_manager = None

        if self.project_storage:
            try:
                QgsApplication.projectStorageRegistry().unregisterProjectStorage(
                    self.project_storage
                )
            except Exception:  # noqa: BLE001 - unloading must always finish
                pass
            self.project_storage = None

        if self.data_item_provider and data_item_provider_registry:
            data_item_provider_registry.removeProvider(self.data_item_provider)
            self.data_item_provider = None

        if self.data_item_gui_provider and data_item_gui_provider_registry:
            data_item_gui_provider_registry.removeProvider(self.data_item_gui_provider)
            self.data_item_gui_provider = None

        # Release the GDAL dataset (and therefore the MySQL session) without
        # deleting the saved connection settings.
        try:
            GeoVCSConnectionManager().close()
        except Exception:  # noqa: BLE001 - unloading must always finish
            pass
