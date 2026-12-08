---
id: IM-8
kind: work
group: general
title: 切片 1：Rust 核心解析序列化与文件头指令提取
status: done
completion_note: '实现 Rust 标准 TOML 读写、文件头指令提取、日期时间与 None 双向转换，并同步扩展类型存根。正文中以 #! 开头的物理行按约定拒绝，包括多行字符串内的行。'
completion_evidence: cargo fmt、cargo fmt --check、cargo clippy --all-targets -- -D warnings、cargo test（3 项）、使用临时 uv 缓存和现有虚拟环境离线运行 just build、uv run python -c 冒烟均通过。构建生成 cp39-abi3 wheel；冒烟在 CPython 3.14 验证。
---

## 目标

在 Rust 扩展模块 `wtoml._core` 中实现标准 TOML 解析/序列化、双向 `none_value` 转换、文件头 `#!define` / `#!script` 指令提取，以及对应的类型存根 `src/wtoml/_core.pyi` 与 Rust 单元测试。

## 验收

- `src/directives.rs`、`src/convert.rs`、`src/lib.rs` 实现完成且所有公共项具备中文注释。
- `parse_raw(text, none_value=None)` 与 `dumps_raw(obj, pretty=False, none_value=None)` 行为符合 `IM-5`、`IM-6`、`IM-7`。
- `just build`、`cargo test`、`cargo clippy -- -D warnings`、`cargo fmt --check` 全部通过。
