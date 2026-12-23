"""Who can open which screen. Students stay in learning screens; teacher view is a summary."""

from .routes import (BOOKS, HOME, LAB, PROFILE, PROGRESS, QUIZ, READER, SCIENCE,
                     LEARNING_MAP, REWARDS, STUDY, TEACHER, WELCOME)

STUDENT_SCREENS = {
    WELCOME, HOME, BOOKS, SCIENCE, QUIZ, LAB, PROGRESS, PROFILE, STUDY, READER,
    LEARNING_MAP, REWARDS,
}
TEACHER_SCREENS = STUDENT_SCREENS | {TEACHER}


def can_open(screen: str, role: str = "student") -> bool:
    allowed = TEACHER_SCREENS if role == "teacher" else STUDENT_SCREENS
    return screen in allowed
