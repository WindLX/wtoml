---
id: IM-7
kind: fact
group: general
title: wtoml 公共 Python API 与 None 语义
verification: verified
---

## 事实陈述

`wtoml` 对外 Python API 对齐 `rtoml` 风格，并提供对称的 `none_value` 配置：
- `wtoml.loads(toml, *, context=None, resolvers=None, script=None, allow_script=False, base_dir=None, none_value=None, resolve=True) -> dict[str, Any]`
- `wtoml.load(file, *, context=None, resolvers=None, script=None, allow_script=False, none_value=None, resolve=True) -> dict[str, Any]`
- `wtoml.dumps(obj, *, pretty=False, none_value=None) -> str`
- `wtoml.dump(obj, file, *, pretty=False, none_value=None) -> int`

`none_value` 语义：
- 读取时默认 `none_value=None`（不做字符串到 `None` 转换）；指定 `none_value`（如 `"null"`）时，值等于该标记字符串的字段解析为 `None`；模板表达式求值结果为 `None` 时直接保留为 `None`。
- 写入时默认 `none_value=None`（跳过值为 `None` 的键）；指定 `none_value` 时将 `None` 序列化为该字符串。

## 来源

2026-12-07 设计访谈确认（Q9=A, Q14=同意 Python API、暂不实现 CLI）。
