# 基金研究台——Vercel 免费部署版

这是可独立上传到 GitHub 并导入 Vercel 的发布目录。它包含静态 PWA、Vercel Python API 和 GitHub Actions 基金数据更新流程。

## 一、上传 GitHub

1. 注册并登录 GitHub，新建一个仓库，建议选择 **Private**。
2. 将本文件夹里面的全部内容上传到仓库根目录；不要只上传外层文件夹。
3. 仓库中不应出现 `data/config.json` 或任何 DeepSeek API Key。

也可以在本目录打开终端，依次运行：

```powershell
git init
git add .
git commit -m "Initial fund insight deployment"
git branch -M main
git remote add origin 你的GitHub仓库地址
git push -u origin main
```

## 二、发布到 Vercel

1. 打开 Vercel，用 GitHub 账号登录。
2. 点击 **Add New → Project**，选择刚建立的仓库。
3. Framework Preset 选择 **Other**，Root Directory 保持仓库根目录。
4. 不需要添加 DeepSeek 环境变量，直接点击 **Deploy**。
5. 部署后会获得免费的 `https://项目名.vercel.app` 地址。

访问 `https://你的地址/api/analyze`，若看到带 `ok: true` 的 JSON，说明云端接口已上线。网页中的 DeepSeek 页面会调用同源 `POST /api/analyze`。

## 三、启用自动更新

GitHub Actions 默认在北京时间/新加坡时间周一至周五 18:30 运行。首次可进入仓库 **Actions → Update fund data → Run workflow** 手动测试。

若自动提交提示权限不足，进入 **Settings → Actions → General → Workflow permissions**，选择 **Read and write permissions**。每次 Actions 成功提交新快照后，Vercel 会自动重新发布。

## 四、安装到 iPhone

用 iPhone Safari 打开 Vercel HTTPS 地址，点击“分享”→“添加到主屏幕”。以后可以从主屏幕全屏启动。

## API Key 安全边界

- API Key 不包含在仓库、HTML、PWA 缓存或基金快照中。
- 用户在页面输入后，Key 会经过你自己的 Vercel 函数转发到 DeepSeek官方 API。
- 函数不主动记录请求正文，但 Vercel 是第三方云平台；不要把 Key 发给不信任的网站。
- DeepSeek API 调用费用由 Key 所属账户承担，Vercel/GitHub 免费托管不等于 DeepSeek 免费。

## 免费版限制

Vercel 和 GitHub 的免费额度、运行时限制及政策可能变化。东方财富公开网页接口没有商业 SLA；更新失败时，仓库会继续保留最后一次成功快照。该项目仅用于数据研究，不构成基金推荐或收益承诺。
