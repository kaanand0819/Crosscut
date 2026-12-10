"""Validated vector annotations stored alongside local video metadata."""
from typing import Literal
from pydantic import BaseModel, Field, model_validator

class Mark(BaseModel):
    kind: Literal['pen','rectangle','arrow','text']
    points: list[tuple[float,float]] = Field(min_length=1,max_length=600)
    color: str = Field(default='#7da5ff',pattern=r'^#[0-9a-fA-F]{6}$')
    text: str = Field(default='',max_length=160)
    start: float = Field(default=0,ge=0,allow_inf_nan=False)
    end: float | None = Field(default=None,ge=0,allow_inf_nan=False)

    @model_validator(mode='after')
    def valid_mark(self):
        if any(not 0<=v<=1 for point in self.points for v in point):
            raise ValueError('Annotation coordinates must be between 0 and 1')
        if self.kind in ('rectangle','arrow') and len(self.points)!=2:
            raise ValueError('This shape requires two endpoints')
        if self.kind=='text' and (len(self.points)!=1 or not self.text.strip()):
            raise ValueError('Text annotations need one position and a label')
        if self.end is not None and self.end<self.start:
            raise ValueError('Annotation end must follow its start')
        return self

class AnnotationDocument(BaseModel):
    marks: list[Mark] = Field(default_factory=list,max_length=200)
    version: Literal[1] = 1
