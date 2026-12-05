"""Independent task planning for Forge.

The planner only converts a user request into a validated task list.
It does not execute tools or modify the agent's execution conversation.
"""

from __future__ import annotations

import json
import re


PLANNER_SYSTEM_PROMPT = """You are Forge's task planner.

Convert the user's request into a practical, ordered execution plan.

Rules:
- Return JSON only. Do not use Markdown fences or explanatory text.
- Use this exact shape:
  {"tasks":[{"id":"task_1","title":"Short title","description":"Specific work to perform","depends_on":[]}]}
- Create one task for a simple request.
- Split substantial requests into small, independently executable tasks.
- Keep tasks meaningful. Do not split every tiny action into a separate task.
- Put tasks in a sensible execution order.
- Use IDs task_1, task_2, task_3, and so on.
- depends_on must contain IDs of tasks that genuinely need to finish first.
- Do not add dependencies merely because one task appears earlier.
- Include enough detail that an executor can perform each task without guessing.
- Do not claim that any task has already been completed.
"""


class TaskPlanError(ValueError):
    """Raised when the model does not return a valid task plan."""


def _extract_json(content: str) -> dict:
    text = (content or "").strip()
    if not text:
        raise TaskPlanError("The model returned an empty task plan.")

    # Accept fenced JSON as a recovery measure, although the planner is
    # explicitly instructed to return plain JSON.
    text = re.sub(r"^\s*```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```\s*$", "", text)

    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        # Some models prepend a short sentence. Only accept a complete JSON
        # object that can be isolated unambiguously.
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise TaskPlanError("The model did not return a JSON task plan.")
        try:
            value = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            raise TaskPlanError(f"The task plan contains invalid JSON: {exc}") from exc

    if not isinstance(value, dict):
        raise TaskPlanError("The task plan must be a JSON object.")
    return value


def validate_plan(payload: dict, max_tasks: int = 20) -> list[dict]:
    """Validate and normalize a planner response."""
    raw_tasks = payload.get("tasks")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise TaskPlanError("The task plan must contain at least one task.")
    if len(raw_tasks) > max_tasks:
        raise TaskPlanError(
            f"The plan contains {len(raw_tasks)} tasks; the limit is {max_tasks}."
        )

    tasks = []
    ids = set()

    for index, raw in enumerate(raw_tasks, start=1):
        if not isinstance(raw, dict):
            raise TaskPlanError(f"Task {index} must be an object.")

        task_id = str(raw.get("id") or f"task_{index}").strip()
        title = str(raw.get("title") or "").strip()
        description = str(raw.get("description") or "").strip()
        dependencies = raw.get("depends_on", [])

        if not task_id or task_id in ids:
            raise TaskPlanError(f"Task {index} has a missing or duplicate ID.")
        if not title:
            raise TaskPlanError(f"Task {task_id} is missing a title.")
        if not description:
            raise TaskPlanError(f"Task {task_id} is missing a description.")
        if not isinstance(dependencies, list):
            raise TaskPlanError(f"Task {task_id} dependencies must be a list.")

        normalized_dependencies = []
        for dependency in dependencies:
            if not isinstance(dependency, str) or not dependency.strip():
                raise TaskPlanError(f"Task {task_id} has an invalid dependency.")
            dependency = dependency.strip()
            if dependency == task_id:
                raise TaskPlanError(f"Task {task_id} cannot depend on itself.")
            if dependency not in normalized_dependencies:
                normalized_dependencies.append(dependency)

        ids.add(task_id)
        tasks.append({
            "id": task_id,
            "title": title,
            "description": description,
            "depends_on": normalized_dependencies,
            "status": "pending",
            "attempts": 0,
            "result": "",
        })

    for task in tasks:
        unknown = set(task["depends_on"]) - ids
        if unknown:
            raise TaskPlanError(
                f"Task {task['id']} depends on unknown task(s): "
                + ", ".join(sorted(unknown))
            )

    # Detect dependency cycles so the task manager cannot deadlock later.
    by_id = {task["id"]: task for task in tasks}
    visiting = set()
    visited = set()

    def visit(task_id):
        if task_id in visiting:
            raise TaskPlanError("The task plan contains a dependency cycle.")
        if task_id in visited:
            return
        visiting.add(task_id)
        for dependency in by_id[task_id]["depends_on"]:
            visit(dependency)
        visiting.remove(task_id)
        visited.add(task_id)

    for task in tasks:
        visit(task["id"])

    return tasks


def create_plan(provider, model: str, request: str, history=None,
                max_tasks: int = 20) -> list[dict]:
    """Ask the configured provider for a plan and return validated tasks."""
    request = (request or "").strip()
    if not request:
        raise TaskPlanError("There is no request to plan.")

    messages = [{"role": "system", "content": PLANNER_SYSTEM_PROMPT}]
    for item in (history or [])[-4:]:
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            messages.append({"role": role, "content": content[-4000:]})
    messages.append({
        "role": "user",
        "content": (
            f"Create an execution plan for this request. "
            f"Return no more than {max_tasks} tasks.\n\n{request}"
        ),
    })

    response = provider.chat(model, messages, [])
    if not isinstance(response, dict):
        raise TaskPlanError("The provider returned an invalid planning response.")
    if response.get("tool_calls"):
        raise TaskPlanError("The planner unexpectedly returned tool calls.")
    payload = _extract_json(response.get("content") or "")
    return validate_plan(payload, max_tasks=max_tasks)
