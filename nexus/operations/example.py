from pydantic import Field, field_validator

from ..core.contracts import Agent, Operation, Record, Task, Workflow


class NotesInput(Record):
    notes: str = Field(min_length=3, max_length=8000)

    @field_validator("notes")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Notes must contain text")
        return value


class Notes(Record):
    points: list[str]
    word_count: int


def organize(context):
    notes = NotesInput.model_validate(context.raw)
    points = [line.strip().lstrip("- ").strip() for line in notes.notes.splitlines() if line.strip().lstrip("- ").strip()]
    return Notes(points=points, word_count=sum(len(point.split()) for point in points))


def plugin():
    return Operation("editorial_notes", (Agent("editor", "Organização determinística de notas"),),
                     (Workflow("organize", NotesInput, (Task("organize_notes", "editor", Notes, organize),)),),
                     monthly_micro_usd=0)

