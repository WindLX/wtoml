---
id: IM-4
kind: term
group: general
title: Resolver（解析函数）
aliases: 解析器,自定义函数
---

## 定义

供模板表达式调用的白名单 Python 函数，来源包括内置安全函数、调用方传入的 `resolvers` 字典，以及在显式授权（`allow_script=True`）时从外部 `.py` 脚本加载的函数。
