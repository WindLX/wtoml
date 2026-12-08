---
id: IM-2
kind: term
group: general
title: Context（求值上下文）
aliases: 上下文,context
---

## 定义

解析和求值阶段共享的变量查找环境，按优先级从高到低依次为：调用方显式注入的 `context` 字典 > 文件内 `#!define` 宏 > 当前 TOML 文档自身的根表字段（支持自引用）。
