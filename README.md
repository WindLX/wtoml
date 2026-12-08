# wtoml

`wtoml` 是一个基于 **Rust (PyO3)** 与 **Python** 构建的单文件增强型 TOML 解析与序列化库。它在保持 `rtoml` 风格简洁接口和严格标准 TOML 兼容性的前提下，提供外部上下文注入、文件头宏定义、安全模板表达式、配置自引用、对称 `None` 映射以及显式授权的 Python Resolver 扩展，适合实验调参、模板配置与批量生成静态 TOML 文件。

## 核心特性

- **严格合法 TOML**：所有宏指令写在文件头注释（`#!define`、`#!script`）中，所有模板写在标准字符串值（`"${expr}"`）中，现有编辑器语法高亮与标准 TOML 解析器均直接兼容。
- **Rust 核心读写**：底层由 Rust `toml` crate 负责解析、序列化与头部指令扫描，支持标准日期时间类型与 `pretty` 格式化输出。
- **双向可配置 `none_value`**：默认严格遵循标准 TOML；显式指定 `none_value="null"` 等标记字符串后，读写两侧自动完成 `None` 对称转换，模板求值也可直接产出 `None`。
- **延迟求值与自引用**：支持外部 `context` 覆盖文件内 `#!define` 宏，并支持跨表与同表兄弟字段自引用，按字段路径粒度懒求值并自动检测循环依赖。
- **安全受限表达式引擎**：基于 Python `ast.parse(..., mode="eval")` 白名单求值，内置常用类型转换、`env`、`path`、`math` 函数与数学常量（`pi`、`tau`、`e`），禁止双下划线反射与未注册函数调用。
- **可控的 Python 扩展**：支持调用方传入 `resolvers` 字典，或仅在显式开启 `allow_script=True` 时加载外部 `.py` 脚本。

## 安装

从 PyPI 安装预编译包（支持 Linux `x86_64`/`aarch64` 与 Windows `x64`）：

```bash
pip install wtoml
# 或使用 uv
uv add wtoml
```

本地源码开发环境安装：

```bash
just setup
```

## 快速上手

```python
import wtoml

config_text = """
#!define base_lr = 0.001
#!define warm_lr = "${base_lr * 0.1}"
#!define tag = "v1"

[train]
batch_size = 64
lr = "${base_lr * (train.batch_size / 32)}"
warmup_lr = "${warm_lr}"
run_name = "exp_${tag}_bs${train.batch_size}"
resume_from = "null"
literal = "$${not_a_template}"
"""

# 传入外部上下文覆盖宏默认值（warm_lr 会基于覆盖后的 base_lr 延迟求值）
cfg = wtoml.loads(
    config_text,
    context={"base_lr": 0.01, "tag": "sweep"},
    none_value="null",
)

print(cfg["train"]["lr"])          # 0.02 (float)
print(cfg["train"]["warmup_lr"])   # 0.001 (float)
print(cfg["train"]["run_name"])    # "exp_sweep_bs64" (str)
print(cfg["train"]["resume_from"]) # None
print(cfg["train"]["literal"])     # "${not_a_template}"

# 导出为标准静态 TOML（适合批量生成实验配置文件）
print(wtoml.dumps(cfg, pretty=True, none_value="null"))
```

## 语法与规则

### 1. 文件头指令（`#!define` / `#!script`）

文件头指令**只能出现在第一个非空、非注释的 TOML 正文行之前**；若正文开始后再出现 `#!` 开头行，会直接抛出带行号的 `WtomlParseError`。

- `#!define <ident> = <toml_value>`：声明文件内默认宏。宏名必须为合法 ASCII 标识符（不支持点号，也不允许重复定义），右侧按标准 TOML 值解析（支持标量、数组、内联表、日期时间及行尾注释）。宏值中可以包含 `${...}` 模板，并在最终上下文下延迟求值。
- `#!script <path>`：声明外部 Python resolver 脚本（路径可用单/双引号包裹）。出于安全考虑，**默认拒绝执行**，仅在调用方显式传入 `allow_script=True` 时加载。相对路径在 `load(path)` 中相对配置文件所在目录解析，在 `loads(text, base_dir=...)` 中相对 `base_dir`（默认当前工作目录）解析。

### 2. 模板表达式与类型还原

- **定界符与转义**：使用 `${expr}` 包裹表达式；使用 `$$` 表示字面量 `$`（例如 `"$${foo}"` 求值为 `"${foo}"`）。
- **单表达式类型还原**：当整个字符串恰好是单个 `${expr}` 时（如 `lr = "${base_lr * 2}"`、`flag = "${x > 0}"`、`ckpt = "${None}"`），直接还原为求值结果的真实 Python 类型；若需强制转为字符串，写 `"${str(port)}"`。
- **混排字符串插值**：当字符串包含其他文本或多个表达式时（如 `"exp_${tag}_${seed}"`），各表达式求值后转为 `str` 并拼接。
- **作用范围**：递归求值所有层级的 Value（标量、数组、嵌套表、表数组），**不对 TOML Key 求值**。

### 3. 变量查找优先级与循环检测

表达式中引用变量时，按以下顺序从高到低查找：

1. 调用方显式注入的 `context` 字典
2. 文件头 `#!define` 宏
3. 当前 TOML 文档根表字段（支持跨表与同表兄弟字段自引用，如 `train.lr` 引用 `train.batch_size`）
4. 内置数学常量兜底：`pi`、`tau`、`e`

所有依赖按字段路径粒度延迟求值；出现未定义变量、非法 AST、未授权脚本或循环引用时，严格抛出携带 `field_path` 与 `expression` 信息的 `WtomlEvalError`。

### 4. 内置函数与外部 Resolver

表达式允许调用白名单注册函数，同名优先级为：**调用方 `resolvers` 字典 > 显式 `script` 参数 > 文件头 `#!script`（按声明顺序后覆盖前） > 内置安全函数**。

- **类型转换与聚合**：`int`、`float`、`str`、`bool`、`len`、`min`、`max`、`sum`、`round`、`abs`、`pow`
- **环境与路径**：`env(name, default=None)`、`path(*parts)`
- **数学函数**：`ceil`、`floor`、`trunc`、`gcd`、`lcm`、`sqrt`、`exp`、`log`、`log2`、`log10`、`sin`、`cos`、`tan`、`asin`、`acos`、`atan`、`atan2`、`hypot`、`radians`、`degrees`、`fabs`、`copysign`、`isclose`、`isfinite`、`isinf`、`isnan`

外部 `.py` 脚本的导出规则按以下顺序生效：

1. 若脚本定义了 `RESOLVERS` 映射，仅导出其中声明的条目；
2. 否则若定义了 `__all__`，仅导出其中声明的名称；
3. 否则自动导出所有不以 `_` 开头的顶层可调用对象。

### 5. `none_value` 对称规则

| 方向             | `none_value=None`（默认）                                     | `none_value="null"`（自定义标记）         |
| ---------------- | ------------------------------------------------------------- | ----------------------------------------- |
| `loads` / `load` | 不转换字符串；仅 `${None}` 等模板表达式直接产出 `None`        | 值等于 `"null"` 的字符串自动解析为 `None` |
| `dumps` / `dump` | 表中值为 `None` 的键被跳过；数组中出现 `None` 报 `ValueError` | 表与数组中的 `None` 均序列化为 `"null"`   |

## Python API 参考

```python
wtoml.loads(
    toml: str,
    *,
    context: ContextMapping | None = None,
    resolvers: ResolverMapping | None = None,
    script: str | Path | None = None,
    allow_script: bool = False,
    base_dir: str | Path | None = None,
    none_value: str | None = None,
    resolve: bool = True,
) -> dict[str, object]

wtoml.load(
    file: str | Path | TextIO,
    *,
    context: ContextMapping | None = None,
    resolvers: ResolverMapping | None = None,
    script: str | Path | None = None,
    allow_script: bool = False,
    none_value: str | None = None,
    resolve: bool = True,
) -> dict[str, object]

wtoml.dumps(
    obj: Mapping[str, object],
    *,
    pretty: bool = False,
    none_value: str | None = None,
) -> str

wtoml.dump(
    obj: Mapping[str, object],
    file: str | Path | TextIO,
    *,
    pretty: bool = False,
    none_value: str | None = None,
) -> int
```

- 传 `resolve=False` 时，仅解析原始 TOML 数据表，不求值模板也不触发 `#!script` 授权检查。
- 异常体系：`WtomlError`（基类）、`WtomlParseError`（TOML 语法或头部指令错误）、`WtomlEvalError`（模板求值、循环引用、未授权脚本或 Resolver 错误）。

## 运行示例

仓库在 `examples/` 下提供了覆盖全部特性的可运行示例：

```bash
# 1. 标准 TOML 读写、双向 none_value、流式 I/O 与 resolve=False
uv run python examples/01_basic_and_none.py

# 2. #!define 延迟求值、${expr} 类型还原与插值、自引用、math 内置函数与循环报错
uv run python examples/02_macros_and_templates.py

# 3. #!script 授权加载、自定义 resolvers 与循环批量生成多份静态 TOML 配置
uv run python examples/03_resolvers_and_scripts.py
```

## 开发、版本管理与自动发布

常用命令可通过 `just --list` 查看：

```bash
just setup                # 同步 Python 开发环境并编译安装 Rust 扩展
just build                # 重新编译安装 wtoml._core
just fmt                  # 格式化 Rust 与 Python 代码
just check                # 运行 cargo fmt/clippy、ruff 与 mypy --strict 检查
just test                 # 运行 Rust 单元测试与 pytest 回归测试
just set-version 0.2.0    # 一键同步更新 Cargo.toml、pyproject.toml、uv.lock 与 Cargo.lock 版本号
```

### 发布到 GitHub Release 与 PyPI

仓库已配置 `.github/workflows/release.yml`。当推送形如 `vX.Y.Z` 的标签时，GitHub Actions 会自动：

1. 校验标签版本与 `Cargo.toml`、`pyproject.toml` 中的版本号完全一致；
2. 构建 Linux（`manylinux` `x86_64` / `aarch64`）、Windows（`x64`）的 `abi3-py39` wheel 以及源码包 `sdist`；
3. 创建 GitHub Release 并自动生成 Release Notes、上传全部构建产物；
4. 通过 PyPI Trusted Publishing（OIDC `id-token: write`）自动发布到 PyPI。

首次发布前，只需在 PyPI 项目后台的 **Publishing -> Add a new pending publisher** 中绑定当前 GitHub 仓库及 workflow 文件名 `release.yml` 即可。标准发版流程：

```bash
just set-version 0.2.0
git add Cargo.toml Cargo.lock pyproject.toml uv.lock
git commit -m "chore(release): bump version to 0.2.0"
git tag v0.2.0
git push origin main --tags
```
