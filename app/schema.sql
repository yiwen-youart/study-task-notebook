CREATE TABLE courses (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, semester TEXT NOT NULL,
 teacher TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE (semester, name)
);
CREATE TABLE tasks (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE RESTRICT,
 title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', due_date TEXT NOT NULL,
 priority TEXT NOT NULL CHECK(priority IN ('low','normal','high')),
 status TEXT NOT NULL CHECK(status IN ('todo','doing','done')), completed_at TEXT,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 CHECK((status='done') = (completed_at IS NOT NULL))
);
CREATE TABLE resources (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE RESTRICT,
 task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL, title TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('web','note')), url TEXT, note TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 CHECK((kind='web' AND url IS NOT NULL AND length(url)>0) OR
       (kind='note' AND url IS NULL AND length(trim(note))>0))
);
CREATE INDEX tasks_course ON tasks(course_id);
CREATE INDEX tasks_status ON tasks(status);
CREATE INDEX tasks_due ON tasks(due_date);
CREATE INDEX resources_course ON resources(course_id);
CREATE INDEX resources_task ON resources(task_id);
PRAGMA user_version=1;
