---
id: IM-5
kind: fact
group: general
title: wtoml 总体架构与职责分工
verification: verified
---

## 事实陈述

`wtoml` 采用 Rust (PyO3) + Python 混合架构，定位为单文件增强型 TOML Python 库（第一阶段不实现 CLI）：
- **Rust 层 (`wtoml._core`)**：负责标准 TOML 解析与序列化、双向 `none_value` 处理以及文件头注释指令提取。
- **Python 层 (`wtoml`)**：负责上下文管理、受限 AST 模板表达式求值、依赖顺序解析与循环检测、外部脚本/Resolver 加载，以及对齐 `rtoml` 的公开 API。
- **格式兼容性**：所有配置文件在求值前必须是严格合法的标准 TOML，可直接复用标准 TOML 解析器与编辑器高亮。

## 来源

2026-12-07 设计访谈确认（Q1=A, Q2=A, Q4=a, Q14=暂不实现 CLI）。
