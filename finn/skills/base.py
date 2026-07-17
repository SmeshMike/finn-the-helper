"""Базовый интерфейс навыка."""
from ..nlu import Utterance


class Skill:
    name = "skill"

    def match(self, utt: Utterance):
        """Разобрать фразу. Вернуть команду (любой объект) или None."""
        return None

    def execute(self, finn, command) -> None:
        """Выполнить команду через интерфейс ядра."""

    def tick(self, finn) -> None:
        """Периодический ход главного цикла (таймеры, фоновые обновления)."""

    def on_other_command(self, finn) -> None:
        """Сработал другой скилл — можно, например, спрятать свой вывод."""
