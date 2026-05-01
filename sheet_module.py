"""Переиспользуемый клиент Google Sheets с авторизацией Service Account.

Модуль предоставляет `GoogleSheetClient` с CRUD-подобными операциями:
- Create: добавление строк в лист
- Read: чтение значений из диапазона
- Update: обновление значений в существующем диапазоне
- Delete: очистка содержимого диапазона
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional, Sequence

from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError


DEFAULT_SCOPES: tuple[str, ...] = ("https://www.googleapis.com/auth/spreadsheets",)


def _load_local_env_file() -> None:
    """Автоматически загружает `.env` из рабочей директории или директории модуля."""
    cwd_env = Path.cwd() / ".env"
    module_env = Path(__file__).resolve().parent / ".env"

    if cwd_env.exists():
        load_dotenv(dotenv_path=cwd_env, override=False)
    elif module_env.exists():
        load_dotenv(dotenv_path=module_env, override=False)
    else:
        # Резервный сценарий: стандартный поиск файла dotenv.
        load_dotenv(override=False)


_load_local_env_file()


class GoogleSheetClient:
    """ООП-обертка для выполнения операций через Google Sheets API.

    Args:
        credentials_path: Путь к JSON-ключу сервисного аккаунта.
            Если не указан, используется переменная `GOOGLE_SERVICE_ACCOUNT_FILE`.
        spreadsheet_id: ID таблицы по умолчанию. Можно переопределить в вызове метода.
        range_name: Диапазон по умолчанию в A1-нотации (например, `Sheet1!A:Z`).
            Можно переопределить в вызове метода.
        scopes: OAuth-scopes для авторизации.
    """

    def __init__(
        self,
        credentials_path: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
        range_name: Optional[str] = None,
        scopes: Optional[Sequence[str]] = None,
    ) -> None:
        self.credentials_path = credentials_path or os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")
        self.spreadsheet_id = spreadsheet_id
        self.range_name = range_name
        self.scopes = tuple(scopes) if scopes is not None else DEFAULT_SCOPES

        if not self.credentials_path:
            raise ValueError(
                "Не указан путь к JSON-ключу сервисного аккаунта. "
                "Передайте `credentials_path` или задайте `GOOGLE_SERVICE_ACCOUNT_FILE`."
            )

        self._service = self._authorize()

    def _authorize(self) -> Resource:
        """Выполняет авторизацию и создает клиент Google Sheets API."""
        try:
            credentials = Credentials.from_service_account_file(
                self.credentials_path,
                scopes=list(self.scopes),
            )
            return build("sheets", "v4", credentials=credentials, cache_discovery=False)
        except FileNotFoundError as exc:
            raise RuntimeError(
                f"Файл ключа сервисного аккаунта не найден: '{self.credentials_path}'."
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"Не удалось инициализировать сервис Google Sheets через Service Account: {exc}"
            ) from exc

    def _resolve_targets(
        self,
        spreadsheet_id: Optional[str],
        range_name: Optional[str],
        require_range: bool = True,
    ) -> tuple[str, Optional[str]]:
        """Определяет spreadsheet_id и range_name из аргументов или значений по умолчанию."""
        final_spreadsheet_id = spreadsheet_id or self.spreadsheet_id
        final_range_name = range_name or self.range_name

        if not final_spreadsheet_id:
            raise ValueError(
                "Не указан Spreadsheet ID. Передайте `spreadsheet_id` в конструкторе "
                "или при вызове метода."
            )
        if require_range and not final_range_name:
            raise ValueError(
                "Не указан диапазон. Передайте `range_name` в конструкторе "
                "или при вызове метода."
            )
        return final_spreadsheet_id, final_range_name

    @staticmethod
    def _prepare_values(values: Sequence[Sequence[Any]]) -> list[list[Any]]:
        """Преобразует входные данные в сериализуемый список списков."""
        if not values:
            raise ValueError("Параметр `values` не должен быть пустым.")
        return [list(row) for row in values]

    def create_rows(
        self,
        values: Sequence[Sequence[Any]],
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
        value_input_option: str = "USER_ENTERED",
        insert_data_option: str = "INSERT_ROWS",
    ) -> dict[str, Any]:
        """Создает данные: добавляет новые строки в диапазон листа."""
        final_spreadsheet_id, final_range_name = self._resolve_targets(spreadsheet_id, range_name)
        payload = {"values": self._prepare_values(values)}

        try:
            return (
                self._service.spreadsheets()
                .values()
                .append(
                    spreadsheetId=final_spreadsheet_id,
                    range=final_range_name,
                    valueInputOption=value_input_option,
                    insertDataOption=insert_data_option,
                    body=payload,
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при создании строк в "
                f"'{final_spreadsheet_id}' / '{final_range_name}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при создании строк: {exc}") from exc

    def read_range(
        self,
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
    ) -> list[list[Any]]:
        """Читает значения из указанного диапазона листа."""
        final_spreadsheet_id, final_range_name = self._resolve_targets(spreadsheet_id, range_name)

        try:
            response = (
                self._service.spreadsheets()
                .values()
                .get(spreadsheetId=final_spreadsheet_id, range=final_range_name)
                .execute()
            )
            return response.get("values", [])
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при чтении диапазона "
                f"'{final_range_name}' из таблицы '{final_spreadsheet_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при чтении диапазона: {exc}") from exc

    def write_range(
        self,
        values: Sequence[Sequence[Any]],
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
        value_input_option: str = "USER_ENTERED",
    ) -> dict[str, Any]:
        """Записывает (перезаписывает) значения в указанный диапазон."""
        final_spreadsheet_id, final_range_name = self._resolve_targets(spreadsheet_id, range_name)
        payload = {"values": self._prepare_values(values)}

        try:
            return (
                self._service.spreadsheets()
                .values()
                .update(
                    spreadsheetId=final_spreadsheet_id,
                    range=final_range_name,
                    valueInputOption=value_input_option,
                    body=payload,
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при записи диапазона "
                f"'{final_range_name}' in '{final_spreadsheet_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при записи диапазона: {exc}") from exc

    def update_range(
        self,
        values: Sequence[Sequence[Any]],
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
        value_input_option: str = "USER_ENTERED",
    ) -> dict[str, Any]:
        """Обновляет существующие значения в диапазоне (alias для write-операции)."""
        return self.write_range(
            values=values,
            range_name=range_name,
            spreadsheet_id=spreadsheet_id,
            value_input_option=value_input_option,
        )

    def clear_range(
        self,
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Удаляет содержимое ячеек через очистку указанного диапазона."""
        final_spreadsheet_id, final_range_name = self._resolve_targets(spreadsheet_id, range_name)

        try:
            return (
                self._service.spreadsheets()
                .values()
                .clear(spreadsheetId=final_spreadsheet_id, range=final_range_name, body={})
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при очистке диапазона "
                f"'{final_range_name}' in '{final_spreadsheet_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при очистке диапазона: {exc}") from exc

    def delete_range(
        self,
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Delete-операция для CRUD-совместимости (очищает содержимое диапазона)."""
        return self.clear_range(range_name=range_name, spreadsheet_id=spreadsheet_id)


if __name__ == "__main__":
    # Демонстрационная конфигурация:
    # - GOOGLE_SERVICE_ACCOUNT_FILE: абсолютный/относительный путь к JSON-ключу
    # - GOOGLE_SHEETS_SPREADSHEET_ID: ID целевой таблицы
    # - GOOGLE_SHEETS_RANGE: диапазон в A1-нотации (по умолчанию все колонки активного листа)
    credentials_file = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")
    demo_spreadsheet_id = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID")
    demo_range_name = os.getenv("GOOGLE_SHEETS_RANGE", "A:Z")

    if not credentials_file or not demo_spreadsheet_id:
        print(
            "Перед запуском демо задайте переменные окружения "
            "GOOGLE_SERVICE_ACCOUNT_FILE и GOOGLE_SHEETS_SPREADSHEET_ID."
        )
    else:
        try:
            client = GoogleSheetClient(
                credentials_path=credentials_file,
                spreadsheet_id=demo_spreadsheet_id,
                range_name=demo_range_name,
            )

            all_values = client.read_range()
            print(f"Подключение успешно. Данные из диапазона '{demo_range_name}':")
            if not all_values:
                print("Диапазон листа пуст.")
            else:
                for row in all_values:
                    print(row)
        except Exception as error:
            print(f"Ошибка в демо-режиме: {error}")
