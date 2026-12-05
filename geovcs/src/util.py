import os
from collections.abc import Generator
from contextlib import contextmanager
from functools import cache
from typing import Any

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QApplication


@cache
def get_icon(file_name: str) -> QIcon:
    return QIcon(
        os.path.join(os.path.dirname(__file__), "..", "asset", "icon", file_name)
    )


@cache
def get_logo() -> QIcon:
    return QIcon(
        os.path.join(os.path.dirname(__file__), "..", "asset", "icon", "logo64.png")
    )


@contextmanager
def busy_cursor() -> Generator[None, Any, None]:
    """Show a wait cursor for the duration of a blocking operation."""
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def safe_text(value: Any, length: int | None = None) -> str:
    """Render an optional database value without breaking the UI."""
    text = "" if value is None else str(value)
    return text[:length] if length is not None else text


def _find_geovcs_browser_item(relative_path: str):
    """Return an existing GeoVCS browser item without creating a new one."""
    from qgis.utils import iface

    from geovcs.src.constant import PROVIDER_KEY

    if iface is None:
        return None

    model = iface.browserModel()
    if model is None:
        return None

    index = model.findPath(f"/{PROVIDER_KEY}/{relative_path}".rstrip("/"))
    if not index.isValid():
        return None

    return model.dataItem(index)


def refresh_geovcs_root_label() -> None:
    """Update the root connection/branch label without rebuilding children.

    Rebuilding the root creates new group items and can add duplicate groups
    to the browser tree, so only the displayed name is refreshed here.
    """
    try:
        item = _find_geovcs_browser_item("")
        if item is not None:
            item.update_label()
    except Exception:  # noqa: BLE001 - browser synchronization is best effort
        pass


def refresh_geovcs_layers() -> None:
    """Refresh the existing GeoVCS Layers group in place."""
    try:
        item = _find_geovcs_browser_item("layers")
        if item is not None:
            item.refresh()
    except Exception:  # noqa: BLE001 - browser synchronization is best effort
        pass


def refresh_geovcs_projects() -> None:
    """Refresh only the existing GeoVCS Projects group.

    Saving a project must not rebuild the browser root: rebuilding it creates
    new group items and can end up adding a second ``GeoVCSProjectGroupItem``
    under the root. When the group is already present, refreshing it in place
    is enough to make the newly saved project visible.
    """
    try:
        item = _find_geovcs_browser_item("projects")
        if item is not None:
            item.refresh()
    except Exception:  # noqa: BLE001 - browser synchronization is best effort
        pass


def refresh_geovcs_save_action() -> None:
    """Synchronize the save action with the current project and connection.

    The action is disabled (and shows a completed icon) when the project that
    is currently loaded already lives in GeoVCS. Otherwise it is enabled as
    long as there is an active connection with a projects table.
    """
    try:
        from qgis.core import QgsApplication
        from qgis.PyQt.QtWidgets import QAction
        from qgis.utils import iface

        from geovcs.src.model import GeoVCSConnectionManager
        from geovcs.src.project_storage import is_geovcs_project_open

        if iface is None:
            return

        main_window = iface.mainWindow()
        if main_window is None:
            return

        action = main_window.findChild(QAction, "GeoVCSSaveProjectAction")
        if action is None:
            return

        default_icon = QgsApplication.getThemeIcon("/mActionSharingExport.svg")

        if is_geovcs_project_open():
            action.setIcon(QgsApplication.getThemeIcon("/mTaskComplete.svg"))
            action.setToolTip("This project is already stored in GeoVCS.")
            action.setEnabled(False)
            return

        action.setIcon(default_icon)
        action.setToolTip("Save the current project to the GeoVCS database.")

        manager = GeoVCSConnectionManager()
        enabled = False
        if manager.is_connected:
            try:
                enabled = manager.has_qgis_projects_table()
            except Exception:  # noqa: BLE001 - action state is best effort
                enabled = False

        action.setEnabled(enabled)
    except Exception:  # noqa: BLE001 - UI synchronization is best effort
        pass


def refresh_version_manager_dock() -> None:
    """Synchronize every open Version Manager dock with the current state.

    Branch lists live in more than one place (the dock combo box, the history
    dialog and the merge dialog). Whenever a branch is created or deleted
    outside the dock, the dock must be refreshed so it does not keep offering
    a branch that no longer exists on the server.
    """
    try:
        from qgis.utils import iface

        from geovcs.src.form.dock_version_manager import (
            GeoVCSDockVersionManagerDock,
        )
        from geovcs.src.model import GeoVCSConnectionManager

        if iface is None:
            return

        main_window = iface.mainWindow()
        if main_window is None:
            return

        manager = GeoVCSConnectionManager()
        for dock in main_window.findChildren(GeoVCSDockVersionManagerDock):
            if manager.is_connected:
                dock.refresh_branches()
            else:
                dock._update_connection_state()
    except Exception:  # noqa: BLE001 - UI synchronization is best effort
        pass
