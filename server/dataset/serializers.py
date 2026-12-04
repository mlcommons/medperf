from rest_framework import serializers
from .models import Dataset
from user.serializers import UserSerializer


class DatasetFullSerializer(serializers.ModelSerializer):
    """A private serializer. used for users who are permitted to see
    "sensitive" information. This serializer is also used for POST"""

    class Meta:
        model = Dataset
        fields = "__all__"
        read_only_fields = ["owner", "state"]

    def _validate_public_dataset(self, data):
        if not data.get("tarball_url") or not data.get("tarball_hash"):
            raise serializers.ValidationError(
                "A public dataset must have a tarball URL and hash"
            )
        if data.get("data_preparation_mlcube") is not None:
            raise serializers.ValidationError(
                "A public dataset cannot have a data preparation container"
            )
        if not data.get("submitted_as_prepared"):
            raise serializers.ValidationError(
                "A public dataset must be submitted as prepared"
            )
        # NOTE: public datasets are created as operational. This is checked
        #       explicitely for the same reason as in DatasetDetailSerializer
        if Dataset.objects.filter(
            state="OPERATION", generated_uid=data["generated_uid"]
        ).exists():
            raise serializers.ValidationError(
                "An Operational dataset with the same "
                "generated UID already exists"
            )

    def validate(self, data):
        if data.get("is_public", False):
            self._validate_public_dataset(data)
        else:
            if data.get("data_preparation_mlcube") is None:
                raise serializers.ValidationError(
                    "A data preparation container must be provided"
                )
            if data.get("tarball_url") or data.get("tarball_hash"):
                raise serializers.ValidationError(
                    "Only public datasets can have a tarball URL and hash"
                )
        return data

    def create(self, validated_data):
        if validated_data.get("is_public", False):
            # public datasets have no preparation step
            validated_data["state"] = "OPERATION"
        return super().create(validated_data)


class DatasetPublicSerializer(serializers.ModelSerializer):
    """A restrictive serializer"""

    class Meta:
        model = Dataset
        exclude = ["report"]


class DatasetDetailSerializer(serializers.ModelSerializer):
    """This is a private serializer like DatasetFullSerializer"""

    class Meta:
        model = Dataset
        fields = "__all__"
        read_only_fields = ["owner", "is_public", "tarball_url", "tarball_hash"]

    def _validate_guid(self, data):
        # NOTE: this is checking the uniqueness of generated_uid across
        #       operational datasets. This check relies on the fact that
        #       such a constraint can only be violated by updating the state.
        #       updating the generated_uid while state is OPERATION is already
        #       not allowed.
        # NOTE: This is written explicitely although the constraint is also
        #       defined in models.py. The reason is that DRF doesn't translate
        #       uniqueness constraint correctly, causing a 500 server error
        #       if the check was left to be done by the database.
        if (
            data.get("state")
            and data["state"] == "OPERATION"
            and self.instance.state == "DEVELOPMENT"
        ):
            constraint = (
                Dataset.objects.all()
                .filter(
                    state="OPERATION",
                    generated_uid=data.get(
                        "generated_uid", self.instance.generated_uid
                    ),
                )
                .exists()
            )
            if constraint:
                raise serializers.ValidationError(
                    "An Operational dataset with the same "
                    "generated UID already exists"
                )

    def validate(self, data):
        if self.instance.state == "OPERATION":
            editable_fields = ["is_valid", "user_metadata"]
            for k, v in data.items():
                value_changed = v != getattr(self.instance, k)
                if k not in editable_fields and value_changed:
                    raise serializers.ValidationError(
                        "User cannot update non editable fields in Operation mode"
                    )
        if (
            "data_preparation_mlcube" in data
            and data["data_preparation_mlcube"] is None
            and not self.instance.is_public
        ):
            raise serializers.ValidationError(
                "A data preparation container must be provided"
            )
        self._validate_guid(data)

        return data


class DatasetWithOwnerInfoSerializer(serializers.ModelSerializer):
    """This is needed when getting datasets and their owners
    with one API call."""

    owner = UserSerializer()

    class Meta:
        model = Dataset
        fields = ["id", "owner"]
