# 内测须知 / Private test notice

The owner sends this to testers with the site address. The shared password goes separately; it is never written
here or anywhere in the repository. English below.

---

## 中文

感谢你参加内测！网站会找出你打天守阁苇名弦一郎时每一次扣血、被打崩和死亡，并告诉你是哪一招打中的。有两种用法：

- **辅助程序**（Windows，推荐）：打的时候开着一个小程序，每一场打完几秒就出报告，不用录像；
- **上传录像**：录下整场再上传，要等一阵才出报告。

### 怎么开始

1. 打开网址，先输入共享密码（用户名 `tester`，密码另外发给你）。
2. 注册你自己的账号。
3. 用辅助程序（下一节），或者在「我的录像」里上传录像。

### 辅助程序

1. 在网站「辅助程序」页点「下载辅助程序」，得到一个 exe。不用安装，放在哪个文件夹都行。
2. 第一次运行时 Windows 可能提示"Windows 已保护你的电脑"：点"更多信息"，再点"仍要运行"。内测期间程序没有代码签名。
3. 在「辅助程序」页点「生成连接码」，复制（它只显示这一次），粘贴到程序里，点「连接」。
4. 开着程序打天守阁弦一郎。最好在进入战斗前就打开它，中途才打开的话，那一场的开头会缺。每一场打完会自动上传，几秒后报告出现在「我的录像」里，标着"辅助程序"。没连上网的时候，战斗先存在电脑上，连上以后再传。
5. 「我的录像」里的「所有战斗的汇总」把你所有的战斗合在一起：最常杀死你的招式和应对方法，每一招来了几次、打中你几次。

要知道的：

- **只支持没装 mod 的只狼 1.06**（Steam 上的最新版本），只支持天守阁弦一郎，不支持心中的弦一郎和剑圣战。装了 Mod Engine（比如 Resurrection）时程序会拒绝记录。
- **只读**：不写游戏内存，不注入代码，不改游戏文件，也不需要管理员权限。只读狼和弦一郎在游戏里的数值：血量、架势、位置和正在播的动画。不截屏，也不读电脑上的其他东西。传到网站的只有这些数字。
- **撤销**：在「辅助程序」页「你的连接」里点「撤销」，程序就再也传不上来。
- **卸载**：关掉程序，删掉程序和它的文件夹 `%LOCALAPPDATA%\SekiroCompanion`。

### 录像要求

- **只支持原版《只狼》的天守阁苇名弦一郎**，三个阶段都可以。不支持装了 mod 的游戏，也不支持再战里的「心中的弦一郎」和剑圣一心战开头的弦一郎。
- **游戏语言**：简体中文、繁體中文或英文。
- **分辨率**：16:9，建议 1080p 或更高。720p 也能分析，但更多失败会显示"招式不确定"。
- **帧率**：30 帧或 60 帧都可以。录制软件要设成**固定帧率**（可变帧率的视频会被拒绝），不要开 HDR。
- 最长 10 分钟，最大 2 GB；MP4、MKV 或 MOV 格式。

### 怎么录，结果最准

- 从战斗一开始就录，录完整场。
- **开场尽早锁定 Boss**。没锁定的时候，系统看不清 Boss 出的是哪一招，这些失败会显示"招式不确定"。
- 不要裁剪画面，不要在画面上加摄像头或文字。

### 要等多久

只有一台机器，录像要排队，一段一段地分析：
- 上传后约 3 分钟，先检查格式和内容；
- 然后分析，时间约是录像长度的 8 到 9 倍。一段 3 分钟的录像大约要 25 分钟。
- 前面有人排队的话要等更久。页面会显示进度，不用一直开着，晚点回来看就行。

### 隐私

- 录像和辅助程序的战斗记录存在 Google Cloud 的美国机房。
- 你的录像、战斗记录和报告只有你自己和管理员（项目作者，为了排查问题）能看到，别的测试者看不到。
- 内测结束后，所有测试者的录像、片段、战斗记录和报告统一删除。
- 这是测试版，可能出错，数据也可能被重置。

### 反馈

最有帮助的是告诉我们：
- 哪一次失败的**招式不对**，或者**时间不对**；
- 有没有**漏掉**的失败，或者**多出来**的失败；
- 辅助程序有没有出错，杀毒软件有没有拦它；
- 页面上哪里看不懂。

直接回复邀请你的人就行，写上录像名和失败的时间（比如"1:58.7 那次不是鹰射"）。

---

## English

Thanks for joining the private test! The site finds every time you lost HP, had your posture broken or died against
Genichiro Ashina at the top of Ashina Castle, and tells you which move hit you. There are two ways to use it:

- **The companion app** (Windows, recommended): keep a small app open while you fight; each fight's report is ready a
  few seconds after it ends, with no recording;
- **Uploading a recording**: record the whole fight and upload it; the report takes a while.

### Getting started

1. Open the site and enter the shared password first (user name `tester`; the password is sent to you separately).
2. Register your own account.
3. Use the companion app (next section), or upload a recording under "Recordings" in the menu.

### The companion app

1. On the site's "Companion App" page, choose "Download the app". It is a single exe: nothing to install, keep it in
   any folder.
2. The first time you run it, Windows may say "Windows protected your PC": choose "More info", then "Run anyway".
   The app is not code-signed during the private test.
3. On the "Companion App" page, choose "Create a connection code", copy it (it is shown only once), paste it into the
   app and choose "Connect".
4. Keep the app open while you fight Genichiro at Ashina Castle. Open it before the fight starts: if you open it
   halfway, that fight's start is missing. Each fight is sent when it ends, and a few seconds later its report is under
   "Recordings", marked "Companion app". When you are offline, fights wait on your computer and go up once you are back
   online.
5. "All Your Fights Together" under "Recordings" adds up all your fights: the moves that kill you most and how to deal
   with them, and how often each move came and hit you.

Good to know:

- **Only unmodded Sekiro 1.06** (the current version on Steam), and only castle Genichiro: not the Reflection of
  Strength rematch nor the Sword Saint fight. With Mod Engine (for example Resurrection) installed, the app refuses to
  record.
- **Read-only**: it never writes to the game, injects code or changes game files, and needs no administrator rights.
  It only reads the game's numbers for Wolf and Genichiro: HP, posture, position and the animation playing. No screen
  capture, nothing else on your computer. Only these numbers are sent to the site.
- **Revoking**: under "Your connections" on the "Companion App" page, choose "Revoke", and the app can no longer send
  anything.
- **Uninstalling**: close the app, then delete it and its folder `%LOCALAPPDATA%\SekiroCompanion`.

### What the recording must be

- **Unmodded Sekiro, Genichiro Ashina at the top of Ashina Castle**, any of his three phases. Modded games are not
  supported, and neither are the Reflection of Strength rematch nor the Genichiro who opens the Isshin fight.
- **Game language**: English, Simplified Chinese or Traditional Chinese.
- **Resolution**: 16:9, 1080p or higher recommended. 720p is analysed too, but more failures will show the move as
  unsure.
- **Frame rate**: 30 or 60 fps. Set your recorder to a **constant frame rate** (variable frame rate videos are
  rejected), and turn HDR off.
- At most 10 minutes and 2 GB; MP4, MKV or MOV.

### How to record for the best results

- Start recording before the fight starts and record the whole fight.
- **Lock on to Genichiro as early as you can.** Without lock-on the system cannot see which move he used, and those
  failures show the move as unsure.
- Don't crop the video or put a webcam or text over the game.

### How long it takes

There is one machine, so recordings wait in line and are analysed one at a time:
- about 3 minutes after the upload, the format and content are checked;
- then the analysis takes about 8 to 9 times the length of the recording: about 25 minutes for a 3-minute fight;
- longer if other recordings are ahead of yours. The page shows the progress; you don't have to keep it open.

### Privacy

- Recordings and the companion app's fight logs are stored in Google Cloud in the United States.
- Your recordings, fight logs and reports are visible only to you and the administrator (the project's author, to look
  into problems); other testers cannot see them.
- When the private test ends, every tester's recordings, clips, fight logs and reports are deleted.
- This is a test version: it may get things wrong, and data may be reset.

### Feedback

What helps most:
- a failure with the **wrong move** or the **wrong time**;
- a failure that was **missed**, or one that **isn't real**;
- the companion app going wrong, or an antivirus blocking it;
- anything on the page that is confusing.

Just reply to the person who invited you, with the recording's name and the failure's time (for example "the one at
1:58.7 was not Hawk Shot").
