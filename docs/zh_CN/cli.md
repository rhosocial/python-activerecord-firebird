# 命令行：查看方言支持情况

Firebird 后端自带一个 CLI，用于在不写代码的情况下查看"这个方言答什么、与共有词汇差在哪"，
以及在连上服务器之后读取真实的库结构。

```bash
python -m rhosocial.activerecord.backend.impl.firebird --help
```

子命令：`info`、`query`、`introspect`、`status`、`named-expression`、
`named-procedure`、`named-procedure-graph`、`named-migration`、`named-connection`。

## `info`：不需要数据库

不带 `--database` 时，`info` 只构造方言类，不连接任何服务器：

```bash
python -m rhosocial.activerecord.backend.impl.firebird info
python -m rhosocial.activerecord.backend.impl.firebird info -v
python -m rhosocial.activerecord.backend.impl.firebird info -vv
python -m rhosocial.activerecord.backend.impl.firebird info -o json
python -m rhosocial.activerecord.backend.impl.firebird info --version 3.0.0
```

这是判断"框架认为这个引擎能做什么"的入口。它回答的是**能力面**，不是"服务器此刻有什么"。

`--version` 在这里很关键：既没有连接、也没有传该参数时，`info` 假定 Firebird 为
**4.0.0**，`supports_*` 的各道版本门就是按这个版本判定的。

### 读输出

协议族清单之后会打印这样一节：

```text
Capability Groups (support degree):
  92 groups (49 generic, 43 specific); 950 members:
  514 reuse, 245 override, 191 proprietary; 436 answers differ from the shared vocabulary

  Shared vocabulary (generic layer)
    cte                                   3 members  (3 reuse)  yes=1 no=0
    array                                 2 members  (2 reuse)  yes=0 no=2
    graph                                17 members  (17 reuse)  yes=0 no=3
    ordered_set_aggregation               1 members  (1 reuse)  yes=0 no=1
    qualify_clause                        1 members  (1 reuse)  yes=0 no=1
    ...
  This backend's own vocabulary (specific layer)
    array                                 2 members  (2 override)  yes=1 no=0
    dialect                              89 members  (47 override, 42 proprietary)  yes=73 no=15
    graph                                 1 members  (1 override)  yes=0 no=0
    ordered_set_aggregation               1 members  (1 override)  yes=0 no=0
    qualify_clause                        1 members  (1 override)  yes=0 no=0
    types                                56 members  (56 proprietary)  yes=28 no=0
```

四个数字是**来由**，不是开关值：

| 词 | 含义 |
|---|---|
| `reuse` | 通用层的实现在生效 |
| `override` | 本后端替换了通用层的 |
| `proprietary` | 通用层从未声明的词汇，本引擎自有 |
| `absent` | 无人声明 |

开关另有一行统计：`yes=… no=…`。若出现 `unresolved=…`，表示那个探针抛了异常——
比如类给不出的服务器版本、或缺失的编译期扩展——**不是**"拒绝"。当前 Firebird 的能力面上
没有这样的条目：本后端的 `version_at_least()` 把未适配的方言当作"未确认"，所以版本门控的
开关在离线时直接答 `False`，而不是抛异常。这也正是 `--version` 值得传、以及连上服务器后
答案可能变化的原因。

`firebird:unsupported` 已经不存在了，上面的分组就是核对方式。过去拒绝被集中到一个单独的
组里；现在每条拒绝都声明在它所拒绝的那个域旁边，`group_for_provider` 便推导出该域的名字，
答案就出现在读者会去找它的地方：

- `array` —— 通用层 `ArrayMixin` 两个开关都拒绝（`yes=0 no=2`），而
  `FirebirdArrayMixin` 答 `supports_array_type=True`（`yes=1 no=0`）；
- `graph` —— 通用层 `GraphMixin` 拒绝三个开关（`yes=0 no=3`），
  `FirebirdUnsupportedGraphMixin.format_match_clause` 对该子句抛异常；
- `ordered_set_aggregation` —— 通用层拒绝该开关（`yes=0 no=1`），
  `FirebirdUnsupportedOrderedSetAggregationMixin` 对 `WITHIN GROUP` 抛异常；
- `qualify_clause` —— 通用层拒绝该开关（`yes=0 no=1`），
  `FirebirdUnsupportedQualifyClauseMixin` 对 `QUALIFY` 抛异常。

后三者在本后端的行上读作 `yes=0 no=0`，因为只装格式化器的组没有开关可统计——拒绝就落在
格式化器上。CLI 测试钉住了这个形状：`groups` 中不得出现 `firebird:unsupported`。

`-v` 会在末尾展开"差异清单"。这里每一条都是 `firebird:` 组，没有任何 `generic:` 组——
因为通用层的每一行都是 `reuse`：本后端是在**增加词汇**，而不是就地改写通用层的名字。

```text
Differences from the shared vocabulary:
  firebird:array (2)
      format_array_expression
      supports_array_type
  firebird:blob (5)
      format_blob_column_expression
      format_blob_literal_expression
      ...
  firebird:graph (1)
      format_match_clause
  firebird:qualify_clause (1)
      format_qualify_clause
```

### `-vv`：诊断视图

`-vv` 会为每个成员追加一行，给出**答案、来由、以及生效声明的类**：

```text
    array                                 2 members  (2 reuse)  yes=0 no=2
        supports_array_access                    False        reuse      <- ArrayMixin
        supports_array_constructor               False        reuse      <- ArrayMixin
    ...
    array                                 2 members  (2 override)  yes=1 no=0
        format_array_expression                  -            override   <- FirebirdArrayMixin
        supports_array_type                      True         override   <- FirebirdArrayMixin
    ...
    dialect                              89 members  (47 override, 42 proprietary)  yes=73 no=15
        supports_decfloat                        True         proprietary <- FirebirdDialect
        supports_create_package                  True         proprietary <- FirebirdDialect
```

`<-` 右边那一列最值得看：

- 提供者是某个**域 mixin**（`ArrayMixin`、`FirebirdArrayMixin` 等）→ 正常，答案属于它
  所在的域。
- 提供者是**方言类自身**（`FirebirdDialect`）→ 答案写在了组合骨架上，而不是某个能力域。
  在本后端，它会以 `dialect` 组的形式出现——报告里最大的组，89 个成员——`supports_decfloat`、
  `supports_create_package` 这类版本门也在这里。请把它们当作类的默认值，而不是某个域深思后
  给出的答案。
- 开关显示 `unresolved(…)` → 依赖类不具备的状态，不可当作拒绝。

### `-o json`

JSON 里同一个结构位于 `capability_surface` 键下，与 `database`、`server`、`features`、
`capabilities`、`suggestions`、`protocols`（`capabilities` 的兼容别名）并列。它含
`target`、`dialect_class`、`groups`、`generic_groups`、`specific_groups`、`differences`、
`totals`；每个组条目有 `layer`、`members`、`reuse`、`override`、`proprietary`、`absent`、
`switches`。

成员的逐项细节**默认不携带**——它按成员重复一个全限定类名，会占掉绝大部分体积；只有 `-vv`
时才带上。

```json
    "totals": {
      "groups": 92,
      "generic_groups": 49,
      "specific_groups": 43,
      "members": 950,
      "reuse": 514,
      "override": 245,
      "proprietary": 191,
      "differences": 436
    }
```

## `rich` 是可选依赖

装了就渲染成表格；没装则同一命令输出 JSON。两者都是正常结果，不是降级错误。本项目的开发
虚拟环境没有 `rich`，所以本地 `info` 打印的是 JSON；表格形式由 CI 的
`Rich rendering smoke` 步骤覆盖——该步骤先安装 `rich`，再跑 CLI 测试。

```bash
pip install rich          # 想要表格
```

程序化调用时不要依赖输出格式，用 `-o json` 明确请求。

## 连上服务器之后：`status` 与 `introspect`

`info` 说的是**方言类**的答案；要判断**这台服务器**的真实情况，需要先连接。

### `status`：服务器此刻的配置与状态

```bash
python -m rhosocial.activerecord.backend.impl.firebird status all \
  --database /path/to/test_db --user SYSDBA --password secret
```

状态类型有 `all`（默认）、`config`、`performance`、`connections`、`storage`、
`databases`、`users`；`--database` 必填，连接字段来自命令行选项或 `FIREBIRD_*` 环境变量。

### `introspect`：库结构

```bash
python -m rhosocial.activerecord.backend.impl.firebird introspect tables \
  --database /path/to/test_db -o json
python -m rhosocial.activerecord.backend.impl.firebird introspect columns orders \
  --database /path/to/test_db -o json
```

`introspect` 提供 29 种类型——`tables`、`views`、`columns`、`indexes`、`foreign-keys`、
`triggers`、`database`、`generators`、`domains`、`exceptions`、`procedures`、`functions`、
`constraints`、`roles`、`privileges`、`charsets`、`collations`、`rdb-dependencies`、
`view-relations`、`publications`、Firebird 明确拒绝的四个运维族（`unused-indexes`、
`table-stats`、`runtime`、`index-stats`）以及三个行数据族（`column-profiles`、
`value-samples`、`join-coverage`）。`--database` 必填。`--async` 会被**拒绝**（退出码 1），
因为 `firebird-driver` 没有异步支持；CLI 不会偷偷改成同步执行却声称是异步。

这一步读的是 catalogue：真实存在哪些表、列、索引、约束、视图、例程。它与能力面是两个不同
的问题——能力面说"我能渲染什么语句"，内省说"库里实际有什么"。

> 本机没有 Firebird 客户端库（`libfbclient`），所以 `status`、`introspect` 以及
> `info --database …` 的连接形态都无法在本地运行。前两者会停在
> `The location of Firebird Client Library could not be determined.` 并以退出码 1
> 结束。CI 会安装客户端库，并针对 Firebird 3、4、5、6-snapshot 运行。

### 版本会改变答案

Firebird 的能力答案在 3.0 与 4.0 上分档：CTE、窗口函数、`BOOLEAN`、identity 列、序列、
package、`OFFSET/FETCH` 自 3.0 起；`DECFLOAT`、`SKIP LOCKED`、窗口帧子句和较新的
identity 拼法自 4.0 起。因此 3.x 服务器会拒绝 4.x 接受的特性，而 5/6 沿用 4.0 的答案。
这就是为什么重要的是连上的版本，而不是类上的默认值。

后端连上服务器后会执行 `introspect_and_adapt()`，把服务器的真实版本写回方言。此后
`supports_*()` 的回答才反映**这台服务器**，而不是类上的默认值。`info --database …` 做的是
同一件事：连接、适配，并报告 `database.connected: true`。所以同一个后端：

- 在离线 `info` 里答的是"类能做什么"（除非 `--version` 另有指定，默认 4.0.0）；
- 在连接并适配之后，同一个问题的答案可能不同。

上面的 `dialect` 组就是证明：默认 `4.0.0` 时统计为 `yes=73 no=15`；传
`--version 3.0.0` 后变成 `yes=68 no=20`，同一个成员也翻转：

```text
        supports_decfloat                        True         proprietary <- FirebirdDialect   # 4.0.0
        supports_decfloat                        False        proprietary <- FirebirdDialect   # 3.0.0
```

要判断一个版本相关的特性到底能不能用，正确顺序是：连接、适配、再问。

```bash
python -m rhosocial.activerecord.backend.impl.firebird info --database /path/to/test_db
python -m rhosocial.activerecord.backend.impl.firebird info -vv
```

## 与代码里调用同一份实现

CLI 与程序用的是同一套内核：

```python
from rhosocial.activerecord.backend.dialect import describe_dialect
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

surface = describe_dialect(FirebirdDialect(version=(4, 0, 0)))                # 摘要
detailed = describe_dialect(
    FirebirdDialect(version=(4, 0, 0)), include_member_detail=True           # 诊断视图
)
```

`describe_dialect` 只需要方言类，不需要连接——这与 `info` 离线可用的原因是同一个。请传入你
希望版本门按之判定的版本；未适配的 `FirebirdDialect()` 仍会报告组与来由，但版本门控的开关
会答 `False`，和离线 CLI 不传 `--version` 时的默认行为一致。

## 相关文档

- **[Firebird 字段类型与方言](../en_US/modeling/field_types.md)** —— 本后端自身的拼写与类型规则
- **[数据库自省](../en_US/introspection/README.md)** —— catalogue 能答什么，以及 Firebird 拒绝哪些族
- **[CLI 用法](../en_US/cli/README.md)** —— 连接参数与其余子命令
- **[能力门控与快速失败](../en_US/introduction/capability_gates.md)** —— 被拒绝的特性如何拒绝而不是被渲染
- **[通用层与具体层](https://github.com/Rhosocial/python-activerecord/blob/main/docs/zh_CN/backend/capability-surface.md)** —— 能力组、来由状态与组合策略
