# Brain Review · 脑影像题库医生质检

[打开医生质控工作台](https://pb21000283.github.io/brain-mri-review/)。当前为外部 866 题，共 672 张不同切片，包含 6 类任务。医生独立判断参考答案是否正确，可选择正确、错误或无法确定。登录后可继续已保存的进度。

正式版本为 `brain-mri-external866-v8`。按最终纳入表顺序编号为 `QC-0001` 至 `QC-0866`，显示原 1,000 题中的行号。搜索范围限于本人分配，支持质控题号、带“原”字的上游序号、稳定 ID 和题干关键词。

两名医生分别独立评完全部 866 题，每人可看全部 672 张切片。双审全部完成时，共有 1,732 份提交，对应 866 道独立题目。两人的进度和判断分别保存，切换前已提交的记录继续计入个人进度。

任务分布为序列识别 155、解剖结构识别 156、解剖功能理解 139、异常筛查 132、病灶定位 160、病灶特征描述 124。保留原图、双语题干、选项顺序及待评答案。老版本的进度分开保存。本次不混入其他题库或未入选的 134 道题。

## 使用方式

- 医生：账号（或邮箱）与密码登录 → 选择任务 → 查看影像和题目 → 保存草稿或提交 → 下次继续。提供密码修改、未保存提醒、图像缩放/亮度/大图、按题号搜索及本人评价 CSV 导出。
- 医生仅需判断“参考答案是否正确”：**正确 / 错误 / 无法确定**。不再要求评价其他维度、填写建议答案或说明理由。中文题目和选项显示在英文上方。选择后点击“提交并下一题”，也可以保存草稿。
- 管理员：网页“质检汇总 → 开通医生账号”可创建新医生，默认分配全部题目；后台脚本可调整六类任务中的任意组合。网页可查看医生进度、题目覆盖数、三种答案判断并导出全部 CSV / JSON。医生互相看不到评价，避免互相影响。
- 管理员在“质检汇总”中可查看双审进度。只要有一人提交就计入“已覆盖题目”，两名医生均提交才计入“已完成双审”。“无法确定”属于有效判断，草稿不计入。两人选择不同的题会计入“判断不同”，建议优先复核。
- 点击“导出双审对照 CSV”可按题号核对两人的当前判断和双审状态。每题一行，草稿和空白都标为“未提交”。两位医生均选“无法确定”时计为判断一致，仍需人工核对参考答案。双审视图仅在当前题库恰有两名启用的医生获分全部题目时显示。
- 修改已提交评价会增加版本并保留 `review_history`，同一医生重复修改同一题只按最新记录计数。

## 架构与边界

前端是静态 HTML / CSS / JavaScript，使用 esbuild 打包。GitHub Pages 托管代码，Supabase 提供邮箱密码登录、PostgreSQL 评价保存和私有题图存储。完整题目和答案也需要登录后从数据库读取，不提交到公开 GitHub 仓库。

GitHub Pages 提供静态托管；跨设备账号和多人评价记录由 Supabase 保存，不能靠 GitHub Pages 本身完成。[GitHub Pages 文档](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)、[Supabase Auth 文档](https://supabase.com/docs/guides/auth)。账号通过服务端管理接口创建；服务端密钥不得进入浏览器。[createUser 文档](https://supabase.com/docs/reference/javascript/auth-admin-createuser)。图片使用私有 bucket 和行级权限策略。[Storage 权限文档](https://supabase.com/docs/guides/storage/security/access-control)。

本版显示参考答案，供医生质检。服务器同时校验题型和题目 ID。每条 `assignments.question_ids` 为该医生在该题库中的稳定 ID 清单，空数组不分配任何题，NULL 沿用题型范围内全量分配。管理员保留全库权限。旧网页如已打开，请刷新后再开始评审。

## 1. 本机启动

需要 Node.js 22+、npm、Python 3.10+。

```bash
cd brain_mri_review_portal
npm ci
npm test
npm run build
npm run preview
```

访问 `http://127.0.0.1:4173`。未配置后端时显示 **2 道明确标记的占位演示题**，不包含医学图像。演示无需账号，记录只保存在当前浏览器，导出文件带 `DEMO-` 前缀。

本服务器安装了隔离的 Node 22，可在当前 shell 使用：

```bash
export PATH=/tmp/brain-review-node/active/bin:$PATH
```

`/tmp` 是临时目录，服务器清理后请正常安装 Node 22+。

## 2. 本地预览外部 866 题

原始题库保持不变。以下脚本校验所有题号、选项及题图 SHA256，只提取显示所需字段，不导出患者/检查标识或原始医学文件路径给网页。生成的 `.local/` 与 `dist/` 均被 Git 忽略。

```bash
python3 scripts/prepare_data.py \
  --release "$STYLE_PAIR1000" \
  --selection "../外部866题数据集说明.md" \
  --output .local/import-external866 --dataset brain-mri-external866-v8
python3 scripts/local_preview.py --bundle .local/import-external866
npm run preview
```

如果浏览器在另一台电脑，通过 SSH 转发服务器端口：

```bash
ssh -L 4173:127.0.0.1:4173 用户名@服务器地址
```

然后在自己电脑打开 `http://127.0.0.1:4173`。这是完整题库的本地演示，评价仍不计为正式质检。不要把这个 `dist/` 直接公开发布；其 `local-data/images` 指向本机数据。正式部署始终由 GitHub Actions 重新构建。

`STYLE_PAIR1000` 指向冻结的 v8 `style_pair1000` 目录。脚本先核对 `verification.json` 的上游哈希，再按表内顺序交叉检查稳定 ID、原行号、参考答案和影像 SHA-256。只将显示字段写入导入包。导出中的 `review_id` 为质控题号，`source_index` 为原序号，`question_id` 为稳定 ID。

## 3. 配置正式 Supabase 后端

1. 创建项目，在 SQL Editor 执行 [supabase/schema.sql](supabase/schema.sql)。脚本可重复执行；建议使用本应用独立的新项目。
2. 在 Authentication → Providers / Sign In 配置中关闭新用户自行注册，保留邮箱密码登录。即使有人自行注册，没有管理员建立的 `profiles` 和任务分配也不能读取题库。
3. 将 Authentication 的 Site URL / Redirect URLs 设为最终 GitHub Pages 地址。
4. 在项目 API 设置获取项目 URL、客户端 **publishable key**（旧版 `anon` key 也支持）与服务端 **secret / service_role key**。前者可放前端；服务端密钥只在服务器终端使用。

在服务器终端安全输入服务端配置，不把密钥写进命令历史：

```bash
read -r -p 'Supabase project URL: ' SUPABASE_URL
export SUPABASE_URL
read -r -s -p 'Server secret/service_role key: ' SUPABASE_SERVICE_ROLE_KEY
export SUPABASE_SERVICE_ROLE_KEY
```

导入数据（此前先执行第 2 节的 `prepare_data.py`）：

```bash
python3 scripts/admin.py import --bundle .local/import-external866
```

本版导入 866 条题目和 672 张题图。导入程序按内容哈希检查图片和题目，拒绝同一题库 ID 下混用不同源文件。

开通管理员与医生账号：

```bash
python3 scripts/admin.py create-user \
  --email admin@example.org --name 项目管理员 --role admin \
  --credentials .local/credentials-admin.json

python3 scripts/admin.py create-user \
  --email doctor01@example.org --name 医生01 \
  --tasks IMI,ASI,AFU,AS,LL,LFD \
  --credentials .local/credentials-doctor01.json
```

随机初始密码写入权限为 `0600` 的本机文件，不显示到日志，也不会自动发邮件。请通过约定渠道把各自账号密码交付给医生，首次登录后使用网页“修改密码”。本版提示首次修改，但不强制首次改密。

调整医生任务、重置密码：

```bash
python3 scripts/admin.py assign --user 医生UUID --tasks AS,LL,LFD
python3 scripts/admin.py reset-password --user 医生UUID
```

停用账号：在 Supabase Table Editor 将 `profiles.active` 设为 `false`。下一次题库、图片、评价读取或保存均会被拒绝；浏览器已经下载的内容不能被远程收回。重新启用设回 `true`。无需删除历史评价。

本机连接正式后端时，复制 `config.example.json` 为 `config.local.json`，设 `demo:false`，填写 `supabaseUrl`、`supabasePublishableKey`，执行 `npm run build`。不要填写服务端密钥，构建器会拒绝 `service_role` / `sb_secret_`。

## 4. 发布到 GitHub Pages

本项目已部署到 `PB21000283/brain-mri-review`，本服务器已配置 `origin`。以下是发布到其他新仓库的操作示例，把本目录作为仓库根目录推送（不是上传整个 World 或原始题库）：

```bash
git remote add origin https://github.com/您的用户名/brain-mri-review.git
git add .
git commit -m "Add physician review portal"
git push -u origin main
```

在仓库 Settings → Secrets and variables → Actions → **Variables** 中设置：

| 变量 | 内容 |
| --- | --- |
| `SUPABASE_URL` | 项目 HTTPS URL |
| `SUPABASE_PUBLISHABLE_KEY` | publishable / anon key，绝不能是服务端密钥 |

在 Settings → Pages → Source 选择 **GitHub Actions**。工作流 [.github/workflows/pages.yml](.github/workflows/pages.yml) 自动安装、测试、构建和发布。首次设置变量后，可在 Actions 手动运行工作流。如果没有配置后端变量，工作流只发布明确标记的两题演示，不会伪装成正式质检。

当前正式网址为 `https://pb21000283.github.io/brain-mri-review/`。两个医生账号可用短账号名登录，不需要真实邮箱。其他账号部署的实际地址以 Pages 页面或部署作业输出为准。

上线使用临时 QA 账号核验登录、分配范围、保存、退出重进、评价隔离、管理员导出和开通账号；验收后移除全部 QA 账号及记录。真实医生账号只进行读取验证，不伪造正式评价。

## 5. 结果与数据管理

`reviews` 每个“医生 × 题库版本 × 题目”保留一个当前版本；`review_history` 保存每次成功写入的不可由医生更改的历史版本。服务器生成医生身份、时间及版本号，前端不能指定他人身份。

管理员网页导出包含题库 ID、question_id、可读题号、任务类别、医生 ID/名称、状态、版本、服务器保存时间和所有评价字段。草稿也导出，并明确标记 `draft`。新版仅写入 `answer_assessment`（`correct` / `incorrect` / `uncertain`）。既有记录和历史版本保留；导出旧记录时保留其原有附加列，新记录不会自动补造旧维度。CSV 做了公式注入转义，JSON 保留原始字符串。正式记录存储在 Supabase 数据库；请按项目规则定期导出备份。历史审计记录可在 Supabase 中查询/导出。

题库一旦进入评审，不要原地修改题干、图片或参考答案。需要新版本时，用新的 `--dataset` 导入，并更新配置 `datasetId`，保留旧评价与原版本的关联。

## 6. 验证与开发

```bash
npm test
python3 -m py_compile scripts/*.py
```

`tests/core.test.mjs` 检查单项必填、三种判断、汇总口径、筛选及导出。`tests/rls.test.mjs` 在本地 PGlite（PostgreSQL）中实际执行 schema 和权限策略，检查匿名拒绝、分配限制、医生互相隔离、禁止角色提升、停用账号、图片权限、提交校验、冲突保护及历史记录。

浏览器测试需要 Python Playwright + Chromium。以下历史测试固定针对初版 2,000 题和旧表单，仅用于复查旧版：

```bash
python3 tests/browser_check.py
```

该历史测试操作初版 2,000 题的本地预览，并通过拦截 HTTP 测试正式前端的 Supabase SDK 登录、分页、保存失败、恢复和密码修改。HTTP 部分是模拟服务，**未连接真实 Supabase**。测试记录只在临时浏览器上下文/内存中保存，不进入正式数据库。输出见 `audit/browser_check.json`，截图见 `audit/screenshots/`（截图不提交 Git）。

工程文件：`src/` 界面与数据访问；`supabase/schema.sql` 数据与权限；`scripts/` 导入、账号与部署辅助；`tests/` 验证；`audit/` 验证摘要。题库导入包及所有真实凭据位于 Git 忽略的 `.local/`。

## 部署管理与验收

- 正式数据通过私有 Storage 和数据库行级权限提供给已开通账号；未登录者不能读取题库或题图。公开 GitHub 仅包含程序、占位演示素材与无凭据的验收摘要。
- 本次通过 Supabase 集成创建数据库迁移及 Edge Functions。`supabase/review-admin/index.ts` 为永久账号管理接口：校验真实登录会话与数据库管理员角色，仅能开通医生。
- `scripts/cloud_bootstrap.ts`、`scripts/bootstrap_client.py` 是本次导入时使用的临时辅助工具。辅助入口绑定指定题库、令牌哈希及到期时间；验收后部署 `scripts/cloud_setup_disabled.ts`，使该入口始终返回 410。服务端密钥始终留在 Supabase 运行环境中，未下载到本机或前端。
- 服务级“允许新用户注册”开关未通过本次集成修改；网页无自行注册入口。即使绕过界面注册，缺少管理员建立的有效 profile 和任务分配也无法读取题库。项目所有者可在 Supabase Authentication 中关闭该开关。当前用户名账号无需邮件确认回调。
- 双审全量分配的只读验收可执行 `python3 tests/balanced_backend_check.py --bundle .local/import-external866 --all-images --output .local/dual866/backend_verified.json`。浏览器写入测试只使用独立临时账号，测试结束后清理该账号及其测试记录。
- 网站技术验收与医学质控分开。医学判断由医生本人填写。

前端不需要、也不会复用之前 Selective Revision 的模型 API 密钥。

## 加载速度优化

题目分页在取得当前账号可见数量后并行读取，最多同时请求 3 页；账号信息与本人评价也并行加载。图片仍从私有存储按原始内容读取，在当前图显示后提前加载后续 3 题，最多 2 个后台图片请求，并为当前题保留请求位置。内存缓存最多保留 18 张图，退出账号时清空；失败预加载不会阻止后续重新读取。

普通切题复用已有题目列表，只更新选中项及评价状态。发布时为 JS/CSS 加入内容版本参数，让刷新后的网页获取对应版本。

`tests/latency_check.py` 是只读测速，不填写医生评价。优化前后使用新浏览器会话、同一服务器网络、连续 8 次切题，每题间隔 1.5 秒模拟读题。结果见 `audit/latency_before.json` 和 `audit/latency_after.json`；网络波动和医生所在网络会影响实际耗时。原始图片内容与题库权限不变。

本次实测：连续切题等待中位数 **951 → 44 ms**（每题间隔 1.5 秒，共 8 次切题）；点登录至首图 **7.56 → 5.71 秒**；随机跳题 **1.25 → 1.13 秒**。这些是当前服务器网络下的一轮完整对比，不代表所有医生网络的固定耗时。完整限制及记录见 [audit/latency_comparison.json](audit/latency_comparison.json)。测速没有提交医生评价。
