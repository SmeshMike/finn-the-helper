"""Навыки Финна. Скилл — это разбор фразы + действие через интерфейс ядра
(finn.set_mood / finn.say / finn.set_background); сами эмоции, дисплей и
поле статуса принадлежат ядру, скилл ими только пользуется.
"""
from .base import Skill
from .emotions import EmotionsSkill
from .timer import TimerSkill

__all__ = ["Skill", "EmotionsSkill", "TimerSkill"]


def default_skills() -> list[Skill]:
    """Порядок важен: таймер разбирается раньше эмоций, чтобы «поставь
    таймер» не перехватилось случайным эмоциональным корнем."""
    return [TimerSkill(), EmotionsSkill()]
