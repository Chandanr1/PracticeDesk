import uuid

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone


class Firm(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [models.CheckConstraint(condition=~Q(name=""), name="firm_name_present")]


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        ACCOUNTANT = "accountant", "Accountant"
        CLIENT = "client", "Client user"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    firm = models.ForeignKey(Firm, on_delete=models.CASCADE)
    role = models.CharField(max_length=16, choices=Role.choices)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "firm"], name="one_membership_per_firm"),
            models.UniqueConstraint(fields=["firm", "id"], name="membership_firm_key"),
            models.CheckConstraint(condition=Q(role__in=["owner", "admin", "accountant", "client"]),
                                   name="valid_practice_role"),
        ]


class Client(models.Model):
    index_version = models.PositiveBigIntegerField(default=0)
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    firm = models.ForeignKey(Firm, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["firm", "id"], name="client_firm_key"),
            models.UniqueConstraint(Lower("name"), "firm", name="unique_client_name_in_firm"),
            models.CheckConstraint(condition=~Q(name=""), name="client_name_present"),
        ]


class Assignment(models.Model):
    # Composite foreign keys in the migration bind both parents to this firm.
    firm = models.ForeignKey(Firm, on_delete=models.CASCADE)
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE)
    client = models.ForeignKey(Client, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["membership", "client"], name="one_client_assignment"),
        ]


class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(Client, on_delete=models.PROTECT)
    uploader = models.ForeignKey(Membership, on_delete=models.PROTECT)
    name = models.CharField(max_length=255)
    digest = models.CharField(max_length=64)
    size = models.PositiveIntegerField()
    kind = models.CharField(max_length=5)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["client", "digest"], name="workspace_digest")]


class Job(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.OneToOneField(Document, on_delete=models.CASCADE)
    state = models.CharField(max_length=12, default="queued")
    stage = models.CharField(max_length=12, default="extract")
    queued_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    due = models.DateTimeField(null=True, default=timezone.now)
    attempt = models.PositiveSmallIntegerField(default=0)
    token = models.UUIDField(null=True)
    expires = models.DateTimeField(null=True)
    error = models.CharField(max_length=48, blank=True)
    active = models.OneToOneField("Revision", null=True, related_name="+", on_delete=models.PROTECT)

    class Meta:
        indexes = [models.Index(fields=["state", "due"]), models.Index(fields=["state", "expires"])]
        constraints = [
            models.CheckConstraint(condition=Q(state="ready", active__isnull=False)
                                   | Q(state__in=["queued", "processing", "failed"], active=None),
                                   name="only_ready_has_revision"),
            models.CheckConstraint(condition=Q(state="processing", token__isnull=False, expires__isnull=False)
                                   | (~Q(state="processing") & Q(token=None, expires=None)),
                                   name="processing_has_lease"),
        ]


class JobEvent(models.Model):
    job = models.ForeignKey(Job, related_name="events", on_delete=models.CASCADE)
    at = models.DateTimeField(default=timezone.now)
    attempt = models.PositiveSmallIntegerField()
    state = models.CharField(max_length=12)
    stage = models.CharField(max_length=12)
    error = models.CharField(max_length=48, blank=True)


class Revision(models.Model):
    id = models.UUIDField(primary_key=True)
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    result = models.JSONField()


class Chunk(models.Model):
    terms = models.TextField(default="")
    meta = models.JSONField(default=dict)
    revision = models.ForeignKey(Revision, on_delete=models.CASCADE)
    page = models.PositiveSmallIntegerField()
    ordinal = models.PositiveIntegerField()
    section = models.CharField(max_length=160, null=True)
    passage = models.TextField()
    anchor = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["revision", "ordinal"], name="revision_position")]
        indexes = [GinIndex(SearchVector("passage", config="simple"), name="chunk_terms"),
                   GinIndex(SearchVector("terms", config="simple"), name="chat_terms")]


class Turn(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE)
    document = models.ForeignKey(Document, null=True, on_delete=models.CASCADE)
    question = models.CharField(max_length=600)
    claims = models.JSONField()
    version = models.PositiveBigIntegerField()
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["assignment", "-created"])]


class HealthJob(models.Model):
    class State(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE)
    state = models.CharField(max_length=12, choices=State.choices, default=State.QUEUED)
    queued_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)
    checksum = models.CharField(max_length=64, blank=True)
    error_code = models.CharField(max_length=32, blank=True)

    class Meta:
        indexes = [models.Index(fields=["state", "queued_at"], name="check_queue")]
        constraints = [
            models.UniqueConstraint(fields=["membership"], condition=Q(state__in=["queued", "running"]),
                                    name="one_pending_check_per_member"),
            models.CheckConstraint(
                condition=Q(state="queued", started_at=None, completed_at=None)
                | Q(state="running", started_at__isnull=False, completed_at=None)
                | Q(state__in=["completed", "failed"], started_at__isnull=False,
                    completed_at__isnull=False),
                name="health_times_match_state",
            ),
        ]
