from qgis.core import (
    Qgis,
    QgsMessageLog,
    QgsProject,
    QgsProjectStorage,
    QgsReadWriteContext,
)

from geovcs.src.model import GeoVCSConnectionManager

PROJECT_STORAGE_TYPE = "geovcs"
PROJECT_STORAGE_URI_PREFIX = f"{PROJECT_STORAGE_TYPE}:"


def project_uri(project_name: str) -> str:
    return f"{PROJECT_STORAGE_URI_PREFIX}{project_name}"


def project_name_from_uri(uri: str | None) -> str | None:
    if not uri or not uri.startswith(PROJECT_STORAGE_URI_PREFIX):
        return None
    return uri[len(PROJECT_STORAGE_URI_PREFIX) :].lstrip("/") or None


def is_geovcs_project_open() -> bool:
    """Return whether the current QGIS project is stored in GeoVCS."""
    return project_name_from_uri(QgsProject.instance().fileName()) is not None


class GeoVCSProjectStorage(QgsProjectStorage):
    """QGIS project storage backed by the GeoVCS ``_qgis_projects`` table."""

    def type(self) -> str:  # noqa: A003 - QGIS API name
        return PROJECT_STORAGE_TYPE

    def visibleName(self) -> str:  # noqa: N802 - QGIS API name
        return "GeoVCS"

    def isSupportedUri(self, uri: str | None) -> bool:  # noqa: N802 - QGIS API
        return project_name_from_uri(uri) is not None

    def listProjects(self, uri: str | None) -> list[str]:  # noqa: N802
        manager = GeoVCSConnectionManager()
        if not manager.is_connected or not manager.has_qgis_projects_table():
            return []

        try:
            return sorted(manager.get_qgis_projects(), key=lambda name: name or "")
        except Exception as exception:  # noqa: BLE001 - browser must not crash
            QgsMessageLog.logMessage(
                f"Unable to list GeoVCS projects: {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            return []

    def readProject(  # noqa: N802 - QGIS API name
        self,
        uri: str | None,
        device,
        context: QgsReadWriteContext,  # noqa: ARG002 - QGIS API signature
    ) -> bool:
        name = project_name_from_uri(uri)
        if not name:
            return False

        manager = GeoVCSConnectionManager()
        if not manager.is_connected:
            QgsMessageLog.logMessage(
                f"Unable to read project '{name}': no active GeoVCS connection.",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            return False

        try:
            content = manager.read_qgis_project(name)
        except Exception as exception:  # noqa: BLE001 - surfaced to QGIS
            QgsMessageLog.logMessage(
                f"Unable to read GeoVCS project '{name}': {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            return False

        if content is None:
            QgsMessageLog.logMessage(
                f"GeoVCS project '{name}' was not found.",
                "GeoVCS",
                Qgis.MessageLevel.Warning,
            )
            return False

        device.write(content)
        device.seek(0)
        return True

    def writeProject(  # noqa: N802 - QGIS API name
        self,
        uri: str | None,
        device,
        context: QgsReadWriteContext,  # noqa: ARG002 - QGIS API signature
    ) -> bool:
        name = project_name_from_uri(uri)
        if not name:
            return False

        manager = GeoVCSConnectionManager()
        if not manager.is_connected:
            QgsMessageLog.logMessage(
                f"Unable to save project '{name}': no active GeoVCS connection.",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            return False

        try:
            content = bytes(device.readAll())
            manager.write_qgis_project(name, content)
            return True
        except Exception as exception:  # noqa: BLE001 - surfaced to QGIS
            QgsMessageLog.logMessage(
                f"Unable to save GeoVCS project '{name}': {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            return False

    def removeProject(self, uri: str | None) -> bool:  # noqa: N802 - QGIS API
        name = project_name_from_uri(uri)
        if not name:
            return False

        manager = GeoVCSConnectionManager()
        if not manager.is_connected:
            return False

        try:
            manager.delete_qgis_project(name)
            return True
        except Exception as exception:  # noqa: BLE001 - surfaced to QGIS
            QgsMessageLog.logMessage(
                f"Unable to remove GeoVCS project '{name}': {exception}",
                "GeoVCS",
                Qgis.MessageLevel.Critical,
            )
            return False
