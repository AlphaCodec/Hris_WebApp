from django import forms

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB is generous for a CSV; catches accidental wrong-file uploads


class UploadForm(forms.Form):
    csv_file = forms.FileField(label="HRIS CSV export")

    def clean_csv_file(self):
        f = self.cleaned_data["csv_file"]
        if f.size == 0:
            raise forms.ValidationError("The uploaded file is empty.")
        if f.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError("File is too large (limit 25 MB).")
        if not f.name.lower().endswith(".csv"):
            raise forms.ValidationError("Please upload a .csv file.")
        return f
