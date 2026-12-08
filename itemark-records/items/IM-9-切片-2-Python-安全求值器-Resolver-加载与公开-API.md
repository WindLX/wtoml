---
id: IM-9
kind: work
group: general
title: 切片 2：Python 安全求值器、Resolver 加载与公开 API
status: done
completion_note: 实现按字段路径惰性求值、AST 白名单、Resolver 与脚本授权，以及公开 TOML 读写 API。同步完成 IM-8 英文诊断与注释修订，并拒绝 bytes/bytearray 序列化。
completion_evidence: 最终 cargo fmt --check、cargo clippy --all-targets -- -D warnings、cargo test（3 项）、使用临时 uv 缓存和现有虚拟环境的离线 just build、Ruff 格式与 lint 检查、mypy src 和公开 API 冒烟均通过。完整 Python 回归测试留给 IM-10。
---

## 目标

在 Python 包 `src/wtoml/` 中实现异常体系、强类型定义、安全 AST 模板求值器（`${expr}` 类型还原/混排插值/转义/自引用/延迟求值/循环检测）、Resolver 与外部脚本加载器，以及对齐 `rtoml` 的 `load`/`loads`/`dump`/`dumps` 公开 API。

## 验收

- `errors.py`、`types.py`、`loader.py`、`eval.py`、`__init__.py` 实现完成，满足 `AGENTS.md`（Python 3.12+ 注解、核心路径无 `Any`、英文注释与诊断）。
- 行为符合 `IM-5`、`IM-6`、`IM-7`。
- `ruff check`、`ruff format --check`、`mypy src` 全部通过。
