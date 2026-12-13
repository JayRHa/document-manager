from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from app.config import Settings
from app.models import Role, User
from app.routers import backup, settings
from app.utils.backup import select_archive
from app.utils.file_security import FileSecurityError, check_document_access, stored_document_path


def test_select_existing_archives_only(tmp_path):
    archive = tmp_path / "manual_20261213.tar.gz"
    archive.touch()
    assert select_archive(tmp_path, archive.name, ".tar.gz") == archive
    with pytest.raises(ValueError):
        select_archive(tmp_path, archive.name, ".zip")
    link = tmp_path / "linked.tar.gz"
    link.symlink_to(archive)
    with pytest.raises(FileNotFoundError):
        select_archive(tmp_path, link.name, ".tar.gz")


def test_missing_backup_returns_404(monkeypatch, tmp_path):
    monkeypatch.setattr(backup, "get_settings", lambda: Settings(backup_folder=str(tmp_path)))
    with pytest.raises(HTTPException) as error:
        backup.delete_backup_file("manual_123.tar.gz", db=None, current_user=None)
    assert error.value.status_code == 404


def test_document_read_uses_role_permissions():
    reader = User(roles=[Role(permissions='["documents.read"]')])
    assert check_document_access(None, reader, "read")
    assert not check_document_access(None, reader, "write")
    assert not check_document_access(None, User(), "read")


def test_document_location(tmp_path):
    storage = tmp_path / "storage"
    storage.mkdir()
    config = Settings(storage_folder=str(storage))
    report = storage / "report.pdf"
    report.touch()
    assert stored_document_path(report, config) == report.resolve()
    link = storage / "linked.pdf"
    link.symlink_to(report)
    for invalid in [link, tmp_path / "other.pdf", storage]:
        with pytest.raises(FileSecurityError):
            stored_document_path(invalid, config)


def test_custom_ocr_tool_requires_deployment_setting(tmp_path, monkeypatch):
    tool = tmp_path / "tesseract"
    tool.touch()
    with pytest.raises(HTTPException):
        settings._validate_tools({"tesseract_path": str(tool)})
    monkeypatch.setattr(settings, "get_settings", lambda: Settings(tesseract_path=str(tool)))
    settings._validate_tools({"tesseract_path": str(tool)})


def test_health_response_hides_internal_details():
    db = Mock()
    db.query.side_effect = RuntimeError("internal detail")
    result = settings.health_check(db)
    assert result["status"] == "unhealthy"
    assert "internal detail" not in str(result)


def test_settings_without_a_provider_and_masked_updates(monkeypatch):
    config = Settings(azure_openai_endpoint=None, openai_api_key="fixture")
    monkeypatch.setattr(settings, "get_settings", lambda db: config)
    db = Mock()
    result = settings.get_extended_settings(db=db)
    assert result.azure_openai_endpoint == ""
    assert result.openai_api_key == settings.MASK
    assert not result.secret_key
    settings.save_setting_to_db(db, "openai_api_key", result.openai_api_key)
    db.commit.assert_not_called()
