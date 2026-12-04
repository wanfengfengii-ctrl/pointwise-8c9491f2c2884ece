# 口述史馆听写与交审服务

地方口述史馆的听写员领取已录访谈，校读员按原声定位疑词，交审员签发固定校样，接班馆员凭交审号签收和复领。服务保留每次稿件调整和校读出处，以便区分重复听写的同字和真正移段的原词。

## 运行

使用 Python 3.11 标准库。在项目根目录运行。

```sh
python3 -B -m desk.http init --db desk.sqlite3
python3 -B -m desk.http serve --db desk.sqlite3 --port 8765
```

`init` 和 `serve` 使用同一份默认种子配置，也接受 `--seed`。重跑会逐项补入缺少的录音和班次，保留已有配置、领取、稿次、批注、交审件和签收。`samples/recordings.json` 提供示例录音的来源标识和具名区间。回听接口给出源录音定位，供馆员用已有音源和播放器回听。

```sh
python3 -B check_project.py
python3 -B -m desk.http demo
```

平台物化时提供 `check_project.py`，完整回归发现并运行 `tests` 包内的测试。`demo` 在临时目录创建 SQLite 库并启动本机 HTTP 服务，使用 `samples/requests.json` 办理一次领取、建稿、回听、移词、旧稿批注、复核、交审和签收，输出实际业务结果。

## HTTP 请求

POST 使用 UTF-8 `application/json` 对象，最多 1 MiB。GET 使用查询参数。录音号、班次号和段号是字符串，稿件号、稿次、批注号和交审号是正整数。

| 方法和路径 | 输入及成功结果 |
| --- | --- |
| `POST /recordings` | `recording_id`、`duration_ms`、`source`、`windows`。`windows` 以段名为键，每项提供 `start_ms`、`end_ms`。返回登记记录。 |
| `GET /listen` | `recording_id`，再选 `window` 或一对 `start_ms`、`end_ms`。返回实际来源、范围及所选段名，直接传区间时段名为 `null`。 |
| `POST /shift` | `shift_id`、`action`。`claim` 传 `recording_id`，返回领取记录。`receive` 传 `bundle_id`，返回签收记录。 |
| `GET /shift` | `shift_id`、可选 `view`。默认 `inbox` 显示待办，`history` 显示领取及有序签收历史。 |
| `POST /drafts` | `recording_id`、非空有序 `segments`。每段给出唯一 `segment_id`、`source` 选择器、`words` 字符串数组。返回 `draft_id` 和初稿次 `revision`。 |
| `POST /save` | `draft_id`、当前 `base_revision` 和按顺序应用的非空 `edits`。返回新稿次。 |
| `GET /draft` | `draft_id`、可选 `revision`。省略稿次时读当前稿。返回正文、原声出处和所读稿次的批注视图。 |
| `POST /note` | `draft_id`、`base_revision`、`segment_id`、`start`、`end`、`comment`，可选布尔 `required`，默认 `true`。返回一个新批注及它在当前稿的落点。 |
| `GET /note` | `note_id`。返回原选区、办理状态及当前落点。 |
| `GET /pending` | `draft_id`。返回仍待核的原意见。 |
| `POST /resolve` | `note_id`、`result`。结果为 `confirmed` 或 `corrected`，同一结果重试返回同一办理结果。 |
| `POST /issue` | `draft_id`、`revision`。返回新固定件、`bundle_id` 和 `first_issue_id`。每次成功签发生成一个件号。可另传 `citation_id`、`citation_epoch` 作带号签发，见 CITATIONS.md。 |
| `GET /receipt` | `bundle_id`。原样复领固定件。 |
| `POST /citations` | `draft_id`、`base_revision`、两个不同 `occurrence_ids`。每稿登记一组共用引文号，见 CITATIONS.md。 |
| `POST /citation-splits` | `citation_id`。返回拆分裁定后的引文信息，重复拆分取原裁定。 |
| `GET /citations` | 仅传 `citation_id` 或原共用 `short_code`。查号不改变状态。 |

录音区间使用整数毫秒，采用 `[start_ms,end_ms)`。允许结束等于录音总时长。稿段的 `source` 选择器可传 `window` 或一对毫秒边界，可附与稿件一致的 `recording_id`。一个词出现保存其录入时的段级出处。

词位从零开始，操作区间为 `[start,end)`。`move` 传 `segment_id`、`start`、`end`、`to_segment_id`、`at`，移动的词保留自己的出现与出处。同段移动以移除源区间后的布局解释 `at`。`delete` 传 `segment_id`、`start`、`end`。`record` 传 `segment_id`、`at`、非空 `words`，在指定位置插入新出现，采用目标段的原声出处。一次保存中的后续操作以先前操作产生的布局为准。

批注的 `original` 保存指定稿次、原段、原词区间及出处。返回的 `placements` 按目标稿的段序和词序排列。一个批注可包含多片段，同段内只有实际相邻的原选词才合并。原选词全消失时，`placement_status` 为 `unplaced` 且 `placements` 为空。历史稿的批注名单只纳入来源不晚于该稿次的意见，办理状态取本次查询的状态。签发时检查该稿件所有待核必核号，并把指定稿次的正文及批注视图一同保存。已冻结校样的复领结果与后续修订和复核相互独立。

HTTP 400 表示格式或业务输入非法，404 表示指定对象不存在，409 表示状态冲突。过期保存返回 `error.current_revision`，交审欠项返回 `error.note_ids`。非法写入和欠项拒绝不产生新业务记录。签收以班次和交审件为键，同班同件重试返回原签收记录。

## 回归场景

- `tests/test_intake.py` 覆盖领取、出处合法性、初稿待办、种子补缺、无效回听和录音终点。
- `tests/test_revision.py` 覆盖过期保存、非法移段时整批回滚、历史稿读取和同段移动词位。
- `tests/test_review.py` 覆盖严格原选区、正常单段回听复核和复核幂等。
- `tests/test_edit_review_handoff.py` 覆盖跨段落点、同段间隔、单词承接、字面相同但编辑历史不同的批注和固定校样。
- `tests/test_handoff.py` 覆盖具体欠项、无落点必核意见、交审与稿件读取口径、班次待办、按件签收和重开服务后复领。
