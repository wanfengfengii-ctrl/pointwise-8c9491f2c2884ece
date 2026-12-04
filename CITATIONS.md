# 引文短号勘误

校读员给同一稿件的两处原词登记共用引文号。交审员可以在签发指定稿次时印出引文号。读者手中的纸件可以凭交审件号核对当时的标注，也可以用印出的短号查询勘误后的出处。

## 请求与回执

沿用 README 的 JSON 请求格式。`citation_id` 和 `citation_epoch` 为正整数。`occurrence_id` 是稿件内的原词出现编号，可从 `/draft` 取得。短号由服务分配，可作为字符串抄录，已分配的号不能用在另一组引文上。

| 请求 | 参数与成功结果 |
| --- | --- |
| `POST /citations` | 传 `draft_id`、当前 `base_revision`、含两个不同原出现编号的 `occurrence_ids`。两个原词均须出现在该当前稿。每稿最多登记一组，返回 201 和引文信息。 |
| `POST /citation-splits` | 传 `citation_id`。返回 200 和拆分裁定后的引文信息。拆分后的代次不同于共用时的代次。重复拆分取回原裁定。 |
| `GET /citations` | 仅传 `citation_id` 或所抄原共用号 `short_code`，返回 200 和引文信息。查号不改变状态。 |
| `POST /issue` | 带号签发在原有 `draft_id`、`revision` 之外同时传本稿的 `citation_id` 和 `citation_epoch`。带号和普通签发都须通过原有签发资格，成功返回 201 和新固定件。 |
| `GET /receipt` | 仍凭 `bundle_id` 复领当时冻结的固定件。班次签收继续使用 `/shift`。 |

引文信息包括 `draft_id`、`citation_id`、现行 `citation_epoch`、原共用号 `short_code`、`old_code_status`、`citations` 和 `stale_issue_policy`。`citations` 列出两处的现用标注。每个标注包含 `occurrence_id`、`short_code` 和该原词的 `source`，沿用原稿词出处格式。`old_code_status` 在拆分前为 `shared`。拆分后依裁定为 `retained`（沿用）、`ambiguous`（歧义）或 `retired`（停用）。歧义时仍返回两处的现用号和出处，原裸号无唯一指向。

带号固定件在 `manuscript` 内附 `citation_id` 和 `citations`。后者只列本次稿次实际包含的登记原词，可以为空。两处文字相同时分别标注各自的原出现和原声。移动词时沿用原出现。同字重录是另一次出现。普通固定件保持原格式。

`stale_issue_policy` 公布全服务采用 `exact` 或 `relabel`。旧代次仍能兑现本次的全部标号时，两种口径都正常签发。旧代次确需换号且公布为 `exact` 时返回 409，`error` 附当前 `citation_epoch` 和 `citations`，本次不产生固定件。公布为 `relabel` 时签发所请稿次，固定件采用现用号，`manuscript.citation_changes` 列出本件每处实际换号的 `occurrence_id`、`old_short_code` 和 `new_short_code`。没有实际换号的原词不进入清单。客户端也可用现代次重新请求签发。

请求字段、原词归属或引文组与稿件的归属不符时返回 400。未知稿件、稿次、引文组或原短号返回 404。登记基础稿过期、同稿重复建组、代次无效或依公布口径无法兑现时返回 409，原有必核欠项仍按原接口报告。拒绝的签发不占用件号。普通校样上的同字正文不构成用号事实。

## 样例

原稿 S 段的「桥」来自 0–4 毫秒。随后在 T 段录入的另一个「桥」来自 4–8 毫秒。两个稿次都可按原入口签发。两处登记共用 Q 后，若只给原稿签过 Q，拆分会把 Q 留给 S 段的那次出现。原稿带旧代次仍可签，另一个「桥」今后只能按其新号印出。若拆分前已有校样给两处都印了 Q，即使来自不同校样或其中一件没有收到签发回包，裸号 Q 也须提示歧义。按实际件号取回的标注及原声出处以该件签发时为准。

`samples/citation-requests.json` 提供上述两处词的普通业务请求。`python3 -B citation_example.py example` 运行样例中的已有入口，显示两个独立固定件及签收、复领结果。运行清单的 `start` 使用本机地址和环境提供的端口，`readiness_path` 读取默认日班。交付后的 `verify` 用业务断言检查带号签发与拆分，失败以非零退出。`demo` 通过实际 HTTP 请求展示这项业务。README 中的原回归与普通演示可继续运行。
