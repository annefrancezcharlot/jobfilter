from flask import Blueprint, render_template, jsonify, request, redirect, flash, url_for
import json
import os
import random
import shutil
from collections import defaultdict
from datetime import datetime, timezone
from dotenv import load_dotenv
from . import db
from .models import JobApplication, Task
from .forms import JobForm, EventForm, LinkForm, TaskForm
from .calendar_utils import add_event, get_upcoming_events, delete_event
from .config import (
    QUOTES_FILE, 
    DATA_CLEAN_3_PATH, 
    HISTORY_PATH, 
    SAVED_JOBS_FILE,
    SAVED_LINKS_FILE,
    CAL_ID,
    configure_logging
)

load_dotenv()

configure_logging()

import logging

def load_data(path):
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read().strip()
            if not content:
                return []  
            return json.loads(content)
    except (json.JSONDecodeError, OSError):
        return []
    

main = Blueprint('main', __name__)
                 
@main.route("/")
def home():
    quotes = load_data(QUOTES_FILE)
    try:
        quote = random.choice(random.choice(list(quotes.values())))
    except:
        quote = "Quote of the day."
    new_jobs = load_data(DATA_CLEAN_3_PATH)[:5]
    events = get_upcoming_events(CAL_ID, n=5)
    tasks = Task.query.all()
    return render_template("home.html", new_jobs=new_jobs, events=events, tasks=tasks, quote=quote)

# CALENDAR

@main.get("/api/private-events")
def private_events_feed():
    events = get_upcoming_events(CAL_ID, n=200)
    return jsonify(events)

@main.delete("/api/delete-event")
def delete_event_api():
    data = request.get_json()
    if not data:
        return jsonify(message="No data"), 400
    event_id = data.get("event_id")
    if not event_id:
        return jsonify(message="No event_id"), 400
    success = delete_event(CAL_ID, event_id)
    if success:
        return jsonify(message="Event deleted!"), 200
    else: 
        return jsonify(message="There was a problem!"), 500


@main.route("/calendar", methods=["GET", "POST"])
def calendar_page():
    form = EventForm()
    if form.validate_on_submit():
        title = form.title.data
        start = form.start.data
        end = form.end.data
        description = form.description.data
        if end <= start:
            flash("Could not add event: end time must be after start time.", "danger")
            return render_template("calendar.html", form=form)
        add_event(CAL_ID, title, start, end, description)
        return redirect(url_for("main.calendar_page"))
    return render_template("calendar.html", form=form)

# JOBS

@main.route("/new_jobs")
def new_jobs():
    data = load_data(DATA_CLEAN_3_PATH)
    grouped = defaultdict(list)

    for item in data:
        dt = datetime.fromisoformat(item["date"])
        date_label = dt.strftime("%A %d %B %Y") 
        item["parsed_date"] = dt
        grouped[date_label].append(item)

    grouped_sorted = dict(sorted(grouped.items(), key=lambda x: datetime.strptime(x[0], "%A %d %B %Y"), reverse=True))

    return render_template("new_jobs.html", grouped_emails=grouped_sorted)
   

@main.route("/history")
def history():
    data = load_data(HISTORY_PATH)
    grouped = defaultdict(list)

    for item in data:
        dt = datetime.fromisoformat(item["date"])
        date_label = dt.strftime("%A %d %B %Y") 
        item["parsed_date"] = dt
        grouped[date_label].append(item)

    grouped_sorted = dict(sorted(grouped.items(), key=lambda x: datetime.strptime(x[0], "%A %d %B %Y"), reverse=True))
    
    return render_template("history.html", grouped_emails=grouped_sorted)


@main.route("/delete_history", methods=["POST"])
def archive_and_delete_history():

    archive_folder = "archive"
    os.makedirs(archive_folder, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archived_file = os.path.join(archive_folder, f"history_{timestamp}")
    shutil.copy2(HISTORY_PATH, archived_file)

    logging.info(f"History archived")

    with open(HISTORY_PATH, "w") as f:
        json.dump([], f, indent=2)

    logging.info(f"History file emptied")

    return redirect(url_for("main.history")) 

@main.route("/saved_jobs")
def saved_jobs():
    data = load_data(SAVED_JOBS_FILE)
    return render_template("saved_jobs.html", data=data)

@main.route("/delete_all_saved", methods=["POST"])
def delete_all_saved():
    with open(SAVED_JOBS_FILE, "w") as f:
        json.dump([], f, indent=2)
    return redirect(url_for("main.saved_jobs")) 

@main.route('/delete_job', methods=['POST'])
def delete_job():
    data = request.get_json()
    link = data.get('link')
    if link:
        file_content = load_data(SAVED_JOBS_FILE)
        updated_content = [job for job in file_content if job.get('link') != link]

        if len(updated_content) < len(file_content):  
            with open(SAVED_JOBS_FILE, "w") as file:
                json.dump(updated_content, file, indent=4)
            return jsonify(message='Job deleted'), 200
        else:
            return jsonify(message='Job not found'), 400
    else:
        return jsonify(message='No job received'), 400
    
@main.route('/save_this_job', methods=['POST'])
def save_this_job():
    data = request.get_json()
    link = data.get('link')
    job = {
        'title': data.get('title'),
        'link': link,
        'company': data.get('company'),
        'location': data.get('location'),
        'type': data.get('type')
        }
    if link:
        file_content = load_data(SAVED_JOBS_FILE)

        if job not in file_content:
            file_content.append(job)
            with open(SAVED_JOBS_FILE, "w") as file:
                json.dump(file_content, file, indent=4)
                return jsonify(message='Job saved!'), 200
        else:
            return jsonify(message='Job already saved!'), 400
    else:
        return jsonify(message='Job could not be saved!'), 400
    
@main.route("/save_job", methods=['GET', 'POST'])
def save_job():
    form = JobForm()
    if form.validate_on_submit():
        title = form.title.data
        link = form.link.data
        company = form.company.data
        location = form.location.data
        job_type = form.type.data
        

        job = {
            'title': title, 
            'link': link,
            'company': company,
            'location': location,
            'type': job_type,
            }
     
       
        if link:
            file_content = load_data(SAVED_JOBS_FILE)
       
            if job not in file_content:
                file_content.append(job)
                with open(SAVED_JOBS_FILE, "w") as file:
                    json.dump(file_content, file, indent=4)

                flash("Job saved successfully!", "success")
            else:
                flash("This job already exists.", "warning")
                
            return redirect(url_for("main.save_job"))
            
    return render_template("save_job.html", form=form)


@main.route('/mark_applied', methods=['POST'])
def mark_applied():

    data = request.get_json()
    
    title = data.get('title')
    company = data.get('company')
    job_type = data.get('type')
    location = data.get('location')
    link = data.get('link')

    applied = True
    
    new_job = JobApplication(
        title =  title,
        company = company,
        location =  location,
        type =  job_type,
        applied_date = datetime.now(timezone.utc).date(),
        status = "Applied"
        )
    
    db.session.add(new_job)
    db.session.commit()

    logging.info(f"Job: {title} written to database")

    file_content = load_data(SAVED_JOBS_FILE)
  
    updated = False
    for job in file_content:
        if job.get('link') == link:
            job['applied'] = applied
            updated = True
            break

    if updated:
        with open(SAVED_JOBS_FILE, "w") as file:
            json.dump(file_content, file, indent=4)
        return jsonify(status='success')
    else:
        return jsonify(status='failed', message='Job not found'), 404


@main.route("/applications")
def applications():
    jobs = JobApplication.query.all()
    return render_template("applications.html", jobs=jobs)

@main.route('/applications/update_status', methods=['POST'])
def update_status():
    data = request.get_json(silent=True) or {}
    job_id = data.get('id')
    status = data.get('status')
    if not job_id:
        return jsonify(ok=False), 400
    job = JobApplication.query.get(job_id)
    if not job:
        return jsonify(ok=False), 404
    job.status = status
    db.session.commit()
    return jsonify(ok=True)

@main.route('/applications/delete', methods=['POST'])
def delete_application():
    data = request.get_json(silent=True) or {}
    job_id = data.get('id')
    if not job_id:
        return jsonify(message="No Job id received"), 400
    job = JobApplication.query.get(job_id)
    if not job:
        return jsonify(message="Job not in database"), 404
    db.session.delete(job)
    db.session.commit()
    return jsonify(message="Job deleted!"), 200

# LINKS

@main.route('/save_link', methods=['GET', 'POST'])
def save_link():
    form = LinkForm()
    if form.validate_on_submit():
        title = form.title.data
        link = form.link.data
        link_type = form.link_type.data
        description = form.description.data
        category = form.category.data

        saved_link = {
            "title": title,
            "link": link,
            "link type": link_type,
            "description": description,
            "category": category
            }
    
        if saved_link: 
            file_content = load_data(SAVED_LINKS_FILE)

            if not any(entry.get("link") == link for entry in file_content):
                file_content.append(saved_link)
                with open(SAVED_LINKS_FILE, "w") as file:
                    json.dump(file_content, file, indent=4)
                    flash("Link saved successfully!", "success")
            else:
                flash("This link already saved.", "warning")
            return redirect(url_for("main.save_link"))

    return render_template("save_link.html", form=form)
    
@main.route('/job_platforms')
def job_platforms():
    data = load_data(SAVED_LINKS_FILE)
    links = [entry for entry in data if entry["category"] == "job_platform"]
    grouped_links = {}
    for link in links:
        grouped_links.setdefault(link["link type"], []).append(link)

    for type_group in grouped_links:
        grouped_links[type_group].sort(key=lambda x:x.get("link", ""))
    return render_template('job_platforms.html', grouped_links=grouped_links)

@main.route("/companies_links")
def companies_links():
    data = load_data(SAVED_LINKS_FILE)
    links = [entry for entry in data if entry["category"] == "company"]
    grouped_links = {}
    for link in links:
        grouped_links.setdefault(link["link type"], []).append(link)

    for type_group in grouped_links:
        grouped_links[type_group].sort(key=lambda x:x.get("link", ""))
    return render_template('companies_links.html', grouped_links=grouped_links)

# TASKS

@main.route('/tasks', methods=['GET', 'POST'])
def tasks():
    form = TaskForm()
    if form.validate_on_submit():
        task_title = form.title.data
        if task_title.strip():
            db.session.add(Task(title=task_title))
            db.session.commit()
        return redirect(url_for("main.tasks", form=form))
    all_tasks = Task.query.all()
    return render_template("tasks.html", form=form, all_tasks=all_tasks)

@main.route('/tasks/done/<int:task_id>')
def mark_task_done(task_id):
    task = Task.query.get_or_404(task_id)
    task.done = not task.done
    db.session.commit()
    return redirect(url_for("main.tasks"))

@main.route("/tasks/delete/<int:task_id>")
def delete_task(task_id):
    task = Task.query.get_or_404(task_id)
    db.session.delete(task)
    db.session.commit()
    return redirect(url_for("main.tasks"))
