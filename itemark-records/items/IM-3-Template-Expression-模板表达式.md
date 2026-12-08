---
id: IM-3
kind: term
group: general
title: Template Expression（模板表达式）
aliases: 模板,插值,interpolation
---

## 定义

写在合法 TOML 字符串值中、以 `${expr}` 包裹的安全 Python 表达式子集（字面量用 `$${...}` 转义）。整个字符串为单一表达式时自动还原为求值结果的真实 Python 类型；与其他文本混排时做字符串插值产出 `str`。
