from django.db import models
from django.utils.translation import gettext_lazy as _


class ContactSource(models.TextChoices):
    CONTACT_FORM = "contact_form", _("Contact form")
    BUG_REPORT = "bug_report", _("Bug report")
    PARTNER_SUPPORT = "partner_support", _("Partner support")


class ContactStatus(models.TextChoices):
    NEW = "new", _("New")
    READ = "read", _("Read")
    RESOLVED = "resolved", _("Resolved")
    SPAM = "spam", _("Spam")
