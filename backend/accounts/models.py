from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver

STUDENT = 'student'
ADMIN = 'admin'


class UserManager(BaseUserManager):
    """Users sign in with their email; there is no username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError('An email address is required.')
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault('is_staff', False)
        extra.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra['is_staff'] = True
        extra['is_superuser'] = True
        return self._create_user(email, password, **extra)


class User(AbstractUser):
    username = None
    email = models.EmailField('email address', unique=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    objects = UserManager()

    @property
    def role(self):
        """'admin' for superusers and members of the admin group, otherwise 'student'."""
        if self.is_superuser or self.groups.filter(name=ADMIN).exists():
            return ADMIN
        return STUDENT

    def __str__(self):
        return self.email


class Profile(models.Model):
    """What the student can edit on the Profile page (v1 table `profiles`). Created on first use."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True, related_name='profile')
    phone = models.CharField(max_length=50, blank=True)
    address = models.CharField(max_length=255, blank=True)
    # FileField, not ImageField: the format is checked from the file's bytes (config.uploads), no Pillow needed.
    photo = models.FileField(upload_to='avatars/', blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Profile of {self.user.email}'


@receiver(post_delete, sender=Profile)
def delete_profile_photo(sender, instance, **kwargs):
    """Deleting a student (cascade) or a profile also deletes the photo file: it must not stay public."""
    if instance.photo:
        instance.photo.delete(save=False)


class Authenticator(models.Model):
    """Authenticator app (TOTP) of a student: confirmed at sign-up, used to reset a forgotten password."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='authenticator')
    secret = models.CharField(max_length=32)
    # Empty until the first correct code: the setup is not finished.
    confirmed_at = models.DateTimeField(null=True, blank=True)
    # 30-second step of the last accepted code: a code is never accepted twice.
    last_used_step = models.BigIntegerField(default=0)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Authenticator of {self.user.email}'
