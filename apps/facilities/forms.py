from django import forms

from apps.facilities.models import Building, Space


class BuildingForm(forms.ModelForm):
    class Meta:
        model = Building
        fields = ("name", "livestock", "animal_count", "animal_group", "location", "description", "is_active")
        widgets = {
            "name": forms.TextInput(attrs={"data-trim-required": "true"}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Le nom du bâtiment est obligatoire.")
        return name


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["animal_count"].required = False

    def clean(self):
        data = super().clean()
        for name in ("livestock", "animal_count", "animal_group"):
            if self.add_prefix(name) not in self.data and name in data:
                data[name] = getattr(self.instance, name)
        if "animal_count" in data and data["animal_count"] is None:
            data["animal_count"] = self.instance.animal_count
        return data


class SpaceForm(forms.ModelForm):
    class Meta:
        model = Space
        fields = ("building", "name", "description", "is_active")
        widgets = {
            "name": forms.TextInput(attrs={"data-trim-required": "true"}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Le nom de l’espace est obligatoire.")
        return name
