# -*- coding: utf-8 -*-
"""JUnit XML 导出：便于 Jenkins / GitLab CI / GitHub Actions 等流水线直接解析测试结果。"""
from __future__ import annotations

import os
from xml.sax.saxutils import escape, quoteattr


def write_junit(run_dict: dict, path: str, suite_name: str) -> str:
    """根据运行结果字典生成 JUnit XML（每个用例一个 testcase）。"""
    cases = run_dict.get("cases", []) or []
    total = len(cases)
    failures = sum(1 for c in cases if c.get("status") == "FAIL")
    skipped = sum(1 for c in cases if c.get("status") == "ABORTED")
    total_time = (run_dict.get("duration_ms", 0) or 0) / 1000.0
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<testsuites tests="{total}" failures="{failures}" errors="0" skipped="{skipped}" time="{total_time:.3f}">',
        f'  <testsuite name={quoteattr(suite_name)} tests="{total}" failures="{failures}" errors="0" '
        f'skipped="{skipped}" time="{total_time:.3f}" timestamp={quoteattr(str(run_dict.get("started_at", "")))}>',
    ]
    for case in cases:
        name = str(case.get("name", "case"))
        ctype = str(case.get("type", "") or "")
        classname = f"{suite_name}.{ctype}" if ctype else suite_name
        case_time = (case.get("duration_ms", 0) or 0) / 1000.0
        status = case.get("status", "PASS")
        lines.append(f'    <testcase classname={quoteattr(classname)} name={quoteattr(name)} time="{case_time:.3f}">')
        if status == "FAIL":
            msg = str(case.get("error") or "用例失败")[:500]
            lines.append(f'      <failure message={quoteattr(msg)} type="AssertionError">')
            detail = []
            for step in case.get("steps", []) or []:
                if step.get("status") == "FAIL":
                    detail.append(
                        f"步骤 {step.get('index')} [{step.get('action', '')}] {step.get('name', '')}: {step.get('message', '')}"
                    )
            lines.append(escape("\n".join(detail) or msg))
            lines.append("      </failure>")
        elif status == "ABORTED":
            lines.append('      <skipped message="用户停止测试"/>')
        out_lines = []
        for step in case.get("steps", []) or []:
            out_lines.append(f"{step.get('index')}. [{step.get('status', '')}] {step.get('name', '')}")
        if out_lines:
            lines.append("      <system-out>")
            lines.append(escape("\n".join(out_lines)))
            lines.append("      </system-out>")
        lines.append("    </testcase>")
    lines.append("  </testsuite>")
    lines.append("</testsuites>")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def junit_summary(path: str) -> dict:
    """读取 JUnit XML 的顶层 testsuite 属性，便于 CI 或测试做轻量校验。"""
    import xml.etree.ElementTree as ET

    root = ET.parse(path).getroot()
    suite = root.find("testsuite") if root.tag == "testsuites" else root
    return dict(suite.attrib) if suite is not None else {}
