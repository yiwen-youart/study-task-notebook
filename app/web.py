from dataclasses import asdict
from urllib.parse import urlsplit

from flask import flash, g, redirect, render_template, request, url_for

from .services import Problem, SINGULAR


def back_url(default):
    # 仅接受来自同一应用的可信列表、详情或首页路径。
    value = request.values.get("back", "")
    try:
        parts = urlsplit(value)
    except ValueError:
        return default
    if (
        not parts.scheme
        and not parts.netloc
        and value.startswith("/")
        and not value.startswith("//")
        and chr(92) not in value
        and not any(ord(c) < 32 for c in value)
        and parts.path.split("/")[1] in {"", "courses", "tasks", "resources"}
    ):
        return value
    return default


class WebController:
    def register(self, app):
        app.add_url_rule("/", "dashboard", self.dashboard)
        for table in SINGULAR:
            prefix = "/" + table
            app.add_url_rule(prefix, table, getattr(self, table))
            defaults = {"table": table}
            app.add_url_rule(
                prefix + "/new",
                table + "_new",
                self.form,
                defaults={**defaults, "record_id": None},
                methods=["GET", "POST"],
            )
            app.add_url_rule(
                prefix + "/<int:record_id>/edit",
                table + "_edit",
                self.form,
                defaults=defaults,
                methods=["GET", "POST"],
            )
            app.add_url_rule(
                prefix + "/<int:record_id>/delete",
                table + "_delete",
                self.delete,
                defaults=defaults,
                methods=["POST"],
            )
        for table in ("tasks", "resources"):
            app.add_url_rule(
                "/" + table + "/<int:record_id>",
                table + "_detail",
                self.detail,
                defaults={"table": table},
            )
        app.add_url_rule(
            "/tasks/<int:record_id>/status",
            "task_status",
            self.task_status,
            methods=["POST"],
        )

    def dashboard(self):
        summary, upcoming, filters = g.service.progress(request.args.get("course_id"))
        courses = g.service.list_courses()
        return render_template(
            "dashboard.html",
            summary=summary,
            upcoming=upcoming,
            filters=filters,
            courses=courses,
            names={c.id: c.name for c in courses},
        )

    def courses(self):
        return render_template("courses.html", courses=g.service.list_courses())

    def tasks(self):
        return self.listing("tasks")

    def resources(self):
        return self.listing("resources")

    def listing(self, table):
        courses = g.service.list_courses()
        find = g.service.find_tasks if table == "tasks" else g.service.find_resources
        error, code = None, 200
        try:
            items, total = find(request.args)
            page = int(request.args.get("page", "1"))
        except Problem as exc:
            items, total, page = [], 0, 1
            error, code = str(exc), exc.code
        allowed = (
            ("q", "course_id", "status", "priority", "due_from", "due_to")
            if table == "tasks"
            else ("q", "course_id", "kind")
        )
        args = {key: request.args[key] for key in allowed if key in request.args}
        return render_template(
            "list.html",
            table=table,
            items=items,
            total=total,
            page=page,
            courses=courses,
            names={c.id: c.name for c in courses},
            args=args,
            error=error,
        ), code

    def detail(self, table, record_id):
        task, attached = None, []
        if table == "tasks":
            item, attached = g.service.get_task(record_id)
        else:
            item = g.service.get_resource(record_id)
            if item.task_id:
                task = g.service.required("tasks", item.task_id)
        return render_template(
            "detail.html",
            item=item,
            table=table,
            course=g.service.required("courses", item.course_id),
            task=task,
            attached=attached,
        )

    def form(self, table, record_id):
        service = g.service
        item = service.required(table, record_id) if record_id is not None else None
        back = back_url(url_for(table))
        values = (
            asdict(item)
            if item
            else {
                "priority": "normal",
                "kind": "note",
                "course_id": request.args.get("course_id", ""),
                "task_id": request.args.get("task_id", ""),
            }
        )
        error, code = None, 200
        if request.method == "POST":
            values = request.form.to_dict()
            save = {
                "courses": service.save_course,
                "tasks": service.save_task,
                "resources": service.save_resource,
            }[table]
            try:
                saved_id = save(values, record_id)
                flash(SINGULAR[table] + "已保存。")
                target = (
                    url_for("courses")
                    if table == "courses"
                    else url_for(table + "_detail", record_id=saved_id)
                )
                return redirect(target, 303)
            except Problem as exc:
                error, code = str(exc), exc.code
        courses = service.list_courses() if table != "courses" else []
        # 用一个查询准备任务选项，浏览器随课程选择过滤。
        options = []
        if table == "resources":
            options = service.repo.task_options()
        return render_template(
            "form.html",
            table=table,
            values=values,
            courses=courses,
            options=options,
            item=item,
            error=error,
            back=back,
        ), code

    def delete(self, table, record_id):
        delete = {
            "courses": g.service.delete_course,
            "tasks": g.service.delete_task,
            "resources": g.service.delete_resource,
        }[table]
        delete(record_id)
        flash(SINGULAR[table] + "已删除。")
        return redirect(url_for(table), 303)

    def task_status(self, record_id):
        g.service.set_status(record_id, request.form.get("status"))
        flash("任务状态已保存。")
        return redirect(url_for("tasks_detail", record_id=record_id), 303)
