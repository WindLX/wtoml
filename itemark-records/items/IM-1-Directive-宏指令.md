---
id: IM-1
kind: term
group: general
title: Directive（宏指令）
aliases: 宏,macro
---

## 定义

写在 TOML 文件中的特殊注释指令（如 `#!define name = <toml_value>`、`#!script <path>`）。在保持文件为严格合法 TOML 的前提下，向解析上下文声明默认变量或外部解析脚本，不进入最终的 TOML 数据表。
