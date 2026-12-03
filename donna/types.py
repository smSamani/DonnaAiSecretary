from __future__ import annotations
from typing import Literal
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, model_validator
from uuid import UUID
class Scope(BaseModel):
    owner: str
    chat: str
class Application(BaseModel):
    """Full record used ONLY to create a case. Defaults here must never be used for updates."""
    model_config = ConfigDict(extra='forbid')
    company: str = Field(min_length=1,max_length=200)
    role: str | None = Field(default=None,max_length=200)
    location: str | None = None
    work_mode: str | None = None
    status: str = 'tracked'
    source_url: str | None = None
    applied_at: datetime | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    requirements: list[str] = Field(default_factory=list,max_length=30)
    strengths: list[str] = Field(default_factory=list,max_length=30)
    gaps: list[str] = Field(default_factory=list,max_length=30)
    summary: str | None = None
    fit_summary: str | None = None
    next_action: str | None = None
    next_action_at: datetime | None = None
    aliases: list[str] = Field(default_factory=list,max_length=10)
    contact_role: str | None = None

ClearableField=Literal['role','location','work_mode','source_url','applied_at','contact_name','contact_email','contact_phone','contact_role','summary','fit_summary','next_action','next_action_at','requirements','strengths','gaps']

class ApplicationPatch(BaseModel):
    """Partial update. No defaults: a field that is absent (or null) is never touched.
    Scalars given here replace the stored value; list fields are APPENDED (deduplicated);
    a field is emptied only when it is named in `clear_fields`."""
    model_config = ConfigDict(extra='forbid')
    company: str | None = Field(default=None,min_length=1,max_length=200)
    role: str | None = Field(default=None,max_length=200)
    location: str | None = None
    work_mode: str | None = None
    status: str | None = Field(default=None,min_length=1,max_length=60)
    source_url: str | None = None
    applied_at: datetime | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    requirements: list[str] | None = Field(default=None,max_length=30)
    strengths: list[str] | None = Field(default=None,max_length=30)
    gaps: list[str] | None = Field(default=None,max_length=30)
    summary: str | None = None
    fit_summary: str | None = None
    next_action: str | None = None
    next_action_at: datetime | None = None
    aliases: list[str] | None = Field(default=None,max_length=10)
    contact_role: str | None = None
    clear_fields: list[ClearableField] | None = Field(default=None,max_length=16)
    def changes(self):
        """Only the fields the caller actually set to a non-null value."""
        return self.model_dump(mode='json',exclude_unset=True,exclude_none=True)
    @model_validator(mode='after')
    def consistent(self):
        both=set(self.clear_fields or []) & set(self.changes())
        if both: raise ValueError(f'cannot both set and clear: {sorted(both)}')
        return self

class Action(BaseModel):
    model_config=ConfigDict(extra='forbid')
    kind: Literal['create_case','update_case','close_case','delete_case','create_reminder','complete_reminder','cancel_reminder','reschedule_reminder','clear_reminders']
    case_id: UUID | None=None
    reminder_id: UUID | None=None
    expected_version: int | None=None
    application: Application | None=None  # create_case only
    application_patch: ApplicationPatch | None=None  # update_case only
    event_kind: Literal['note','follow_up_email','call','interview','status_change','response'] | None=None
    note: str | None=Field(default=None,max_length=8000)
    status: str | None=None
    task: str | None=Field(default=None,max_length=1000)
    due: datetime | None=None
    def payload(self):
        """Canonical stored/fingerprinted form: only fields that were really set."""
        return self.model_dump(mode='json',exclude_unset=True,exclude_none=True)
    @model_validator(mode='after')
    def valid(self):
        if self.kind=='create_case' and not self.application: raise ValueError('application required')
        if self.kind!='create_case' and self.application: raise ValueError('application is only for create_case; use application_patch to update a case')
        if self.kind!='update_case' and self.application_patch: raise ValueError('application_patch is only for update_case')
        if self.kind in {'update_case','close_case','delete_case'} and (not self.case_id or self.expected_version is None): raise ValueError('resolved case/version required')
        if self.kind=='update_case' and not (self.note or self.status or (self.application_patch and self.application_patch.changes()) or (self.application_patch and self.application_patch.clear_fields)): raise ValueError('update is empty')
        if self.application_patch and self.status and self.application_patch.status and self.application_patch.status!=self.status: raise ValueError('status given twice with different values')
        if self.kind=='create_reminder' and not self.task: raise ValueError('task required')
        if self.kind in {'create_reminder','reschedule_reminder'} and (not self.due or self.due.utcoffset() is None): raise ValueError('timezone-aware due required')
        if self.kind in {'complete_reminder','cancel_reminder','reschedule_reminder'} and (not self.reminder_id or self.expected_version is None): raise ValueError('reminder/version required')
        return self
