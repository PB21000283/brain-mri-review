# Brain Review · 脑影像题库医生质检

这是 2,000 题脑影像题库的医生质检网站。医生登录后，查看原始题图、英文及中文题目和待核对的参考答案，填写结构化评价；管理员可以汇总和导出结果。

**当前状态：源码已推送 GitHub，演示网站已发布；完整 2,000 题的本地预览与离线测试已完成。尚未连接真实 Supabase 项目，尚未创建真实医生账号。** 公网网站目前只有 2 道明确标记的占位演示题，用于预览界面；未公开上传真实题库和医学图像。演示评价仅保存在当前浏览器，不属于正式医生质检记录。

- 演示网址：<https://pb21000283.github.io/brain-mri-review/>
- 代码仓库：<https://github.com/PB21000283/brain-mri-review>
- 上线验收：[audit/github_deployment.json](audit/github_deployment.json)。`audit/verification.json` 保留上线前的本地验收快照。

## 使用方式

- 医生：邮箱与密码登录 → 选择任务 → 查看影像和题目 → 保存草稿或提交 → 下次继续。提供密码修改、未保存提醒、图像缩放/亮度/大图、按题号搜索及本人评价 CSV 导出。
- 质检维度：图像可判读性、参考答案正确性、题干/选项质量、题型匹配、左右方位、中英文一致性、综合处理建议。参考答案有误时填写建议答案和理由；允许“无法确定”和“需会诊”。
- 管理员：后台脚本开通账号、分配五类任务中的任意组合；网页查看医生进度、题目覆盖数、处理建议并导出全部 CSV / JSON。医生互相看不到评价，避免互相影响。
- 修改已提交评价会增加版本并保留 `review_history`；不覆盖历史。提交状态按当前版本统计。需要双医生独立评审时，将同一题型同时分配给两人。

## 架构与边界

前端是静态 HTML / CSS / JavaScript，使用 esbuild 打包。GitHub Pages 托管代码，Supabase 提供邮箱密码登录、PostgreSQL 评价保存和私有题图存储。完整题目和答案也需要登录后从数据库读取，不提交到公开 GitHub 仓库。

GitHub Pages 提供静态托管；跨设备账号和多人评价记录由 Supabase 保存，不能靠 GitHub Pages 本身完成。[GitHub Pages 文档](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)、[Supabase Auth 文档](https://supabase.com/docs/guides/auth)。账号通过服务端管理接口创建；服务端密钥不得进入浏览器。[createUser 文档](https://supabase.com/docs/reference/javascript/auth-admin-createuser)。图片使用私有 bucket 和行级权限策略。[Storage 权限文档](https://supabase.com/docs/guides/storage/security/access-control)。

本版按“显示参考答案后质检”设计；不是独立盲测。任务权限按题型分配，暂未提供任意题号区间的分配页面。医生看到的是待评题库，不是经过临床验证的医学结论。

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

## 2. 本地预览完整 2,000 题

原始题库保持不变。以下脚本校验所有题号、选项及题图 SHA256，只提取显示所需字段，不导出患者/检查标识或原始医学文件路径给网页。生成的 `.local/` 与 `dist/` 均被 Git 忽略。

```bash
python3 scripts/prepare_data.py \
  --release /cpfs01/projects-HDD/cfff-afe2df89e32e_HDD/public/revision_omnialigned2000_v3_20261205/data/release_v3
python3 scripts/local_preview.py
npm run preview
```

如果浏览器在另一台电脑，通过 SSH 转发服务器端口：

```bash
ssh -L 4173:127.0.0.1:4173 用户名@服务器地址
```

然后在自己电脑打开 `http://127.0.0.1:4173`。这是完整题库的本地演示，评价仍不计为正式质检。不要把这个 `dist/` 直接公开发布；其 `local-data/images` 指向本机数据。正式部署始终由 GitHub Actions 重新构建。

题库版本 `brain-mri-2000-v3`，独立题数 2,000，图像 1,144 张；每题先英文后中文，不按语言重复计算题数。IMI 854、ASI 679、AS 293、LL 143、LFD 31。左右语义与原题库一致，保留原图方位标注，不镜像图像。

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
python3 scripts/admin.py import --bundle .local/import
```

导入按图片内容哈希命名，可以中断后重跑；同一题库 ID 的源文件哈希不同会拒绝混用。完成后逐条核对服务器题目内容。导入约 62 MiB 题图，1,144 个图像请求，外加数据库请求；这不是模型实验，不调用任何大模型 API。

开通管理员与医生账号：

```bash
python3 scripts/admin.py create-user \
  --email admin@example.org --name 项目管理员 --role admin \
  --credentials .local/credentials-admin.json

python3 scripts/admin.py create-user \
  --email doctor01@example.org --name 医生01 \
  --tasks IMI,ASI,AS,LL,LFD \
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

当前演示网址为 `https://pb21000283.github.io/brain-mri-review/`。配置后端、导入完整题库并重新部署后，医生才能使用管理员开通的真实账号进行正式质检。其他账号部署的实际地址以 Pages 页面或部署作业输出为准。

上线后先用两名测试医生核验：登录、分配可见范围、保存、退出重进、无法互看评价；再用管理员导出核对。当前自动测试不能替代真实云端配置的最终验收。

## 5. 结果与数据管理

`reviews` 每个“医生 × 题库版本 × 题目”保留一个当前版本；`review_history` 保存每次成功写入的不可由医生更改的历史版本。服务器生成医生身份、时间及版本号，前端不能指定他人身份。

管理员网页导出包含题库 ID、question_id、可读题号、任务类别、医生 ID/名称、状态、版本、服务器保存时间和所有评价字段。草稿也导出，并明确标记 `draft`。CSV 做了公式注入转义，JSON 保留原始字符串。正式记录存储在 Supabase 数据库；请按项目规则定期导出备份。历史审计记录可在 Supabase 中查询/导出。

题库一旦进入评审，不要原地修改题干、图片或参考答案。需要新版本时，用新的 `--dataset` 导入，并更新配置 `datasetId`，保留旧评价与原版本的关联。

## 6. 验证与开发

```bash
npm test
python3 -m py_compile scripts/*.py
```

`tests/core.test.mjs` 检查提交必填、答案修正、无法确定、筛选及导出。`tests/rls.test.mjs` 在本地 PGlite（PostgreSQL）中实际执行 schema 和权限策略，检查匿名拒绝、分配限制、医生互相隔离、禁止角色提升、停用账号、图片权限、提交校验、冲突保护及历史记录。

浏览器测试需要 Python Playwright + Chromium。先准备完整本地预览并启动 4173 端口，再运行：

```bash
python3 tests/browser_check.py
```

该测试操作真实 2,000 题的本地预览，并通过拦截 HTTP 测试正式前端的 Supabase SDK 登录、分页、保存失败、恢复和密码修改。HTTP 部分是模拟服务，**未连接真实 Supabase**。测试记录只在临时浏览器上下文/内存中保存，不进入正式数据库。输出见 `audit/browser_check.json`，截图见 `audit/screenshots/`（截图不提交 Git）。

工程文件：`src/` 界面与数据访问；`supabase/schema.sql` 数据与权限；`scripts/` 导入、账号与部署辅助；`tests/` 验证；`audit/` 验证摘要。题库导入包及所有真实凭据位于 Git 忽略的 `.local/`。

## 当前未完成的正式启用项

- GitHub 仓库与 HTTPS 演示网页已上线。
- 尚未完成 Supabase 授权/配置，尚未执行真实云端建表、图像上传、账号创建和端到端验收。可以添加并授权 Supabase 应用后继续配置，或在服务器提供项目连接信息。
- 尚无真实医生评价；自动测试与本地演示不能代表题库已经通过质检。

前端不需要、也不会复用之前 Selective Revision 的模型 API 密钥。
