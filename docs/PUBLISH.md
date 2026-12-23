# 首次发布 / First release

1. 在源码仓库核对 `git remote -v`、`git log --format=fuller` 和 `git ls-files`。选择愿意公开的 GitHub 账号。GitHub 会显示仓库所有者、推送者及公开活动，匿名本地提交不能隐藏这些信息。
2. 在本机设置可选的 `HGD_PRIVATE_MARKERS`，用竖线分隔用户名、项目名等私有关键字。运行 `python scripts/release.py`，检查生成的两个 ZIP、SHA256SUMS、署名、授权和图片。只发布本仓库和审核过的发行文件。不要推送上一级目录。
3. 在 GitHub 创建空仓库 HaGemDex，先选 Private，开启私密漏洞报告。确认远端、账号和可见性后，添加远端并推送 main 和 v1.0.0 标签。等待各系统 CI，记录实际通过的平台。
4. 以 v1.0.0 创建草稿 Release，粘贴 [Release 文案](RELEASE.md)，上传两个 ZIP 和 SHA256SUMS。公开前再次检查安装说明和账号资料，再切换可见性并发布。

Use a separate empty repository, review owner visibility and asset licenses, inspect CI and test downloaded artifacts before public release. Only the install ZIP contains the minimal runtime distribution. The source ZIP also contains the developer tools and panel sources.
