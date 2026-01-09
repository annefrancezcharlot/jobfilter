from flask_wtf import FlaskForm
from wtforms import StringField, RadioField, TextAreaField, DateField, TimeField, DateTimeLocalField, SubmitField, URLField
from wtforms.validators import DataRequired, Optional

class EventForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired()])
    start = DateTimeLocalField("Start", format="%Y-%m-%dT%H:%M", validators=[DataRequired()])
    end = DateTimeLocalField("End", format="%Y-%m-%dT%H:%M", validators=[DataRequired()])
    description = StringField("Description")
    submit = SubmitField("Add Event")

class JobForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired()])
    link = StringField("Link", validators=[DataRequired()])
    company = StringField("Company")
    location = StringField("Location")
    type = StringField("Employment type")
    submit = SubmitField("Save Job")

class LinkForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired()])
    link = StringField("Link", validators=[DataRequired()])
    link_type = StringField("Type", validators=[DataRequired()])
    description = StringField("Description")
    category = RadioField(
        "Category",
        choices=[
            ("job_platform", "Job Platform"),
            ("company", "Company"),
        ],
        validators=[DataRequired()])
    submit = SubmitField("Save Link")

class TaskForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired()])
    submit = SubmitField("Add Task")