# 内测须知 / Private test notice

The owner sends this to testers with the site address. The shared password goes separately; it is never written
here or anywhere in the repository. English below.

---

## 中文

感谢你参加内测！你打天守阁苇名弦一郎、义父、巴流弦一郎或剑圣一心时每一次扣血、被打崩和死亡，这里都会找出来，并告诉你是哪一招打中的。有两种用法：

- **辅助程序**（Windows，推荐）：一个程序就够了。打的时候开着它，每一场打完几秒就出报告；报告、汇总、招式表、上传录像都在程序窗口里。
- **只用浏览器**：在网站上上传整场的录像，要等一阵才出报告。上传录像目前只支持天守阁弦一郎。

### 用辅助程序

1. 下载：https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/releases/download/companion-v0.4.0/SekiroCompanion-0.4.0.exe 。是一个 exe，不用安装，放在哪个文件夹都行。
2. 第一次运行时 Windows 可能提示"Windows 已保护你的电脑"：点"更多信息"，再点"仍要运行"。内测期间程序没有代码签名。
3. 在程序里输入邀请里给你的网址，点"打开"。接着会要共享密码：用户名 `tester`，密码另外发给你。勾上"记住"，以后就不用再输。
4. 在程序窗口里注册你自己的账号（以后直接登录）。登录后几秒内，窗口上方的"账号"会变成"已连接"。不用复制任何连接码。
5. 开着程序打天守阁弦一郎、义父、巴流弦一郎或剑圣一心（0.3.0 起支持义父，0.4.0 起支持巴流弦一郎和剑圣一心；旧版程序不记新加的 Boss）。最终战里先打的巴流弦一郎和后面的剑圣一心算两场，各出各的报告。最好在进入战斗前就打开它，中途才打开的话，那一场的开头会缺。每一场打完会自动上传，几秒后点窗口上方的"最新报告"就能看到。没连上网的时候，战斗先存在电脑上，连上以后再传。
6. 窗口上方的按钮：「我的战斗」是你所有的战斗和录像；「战斗汇总」把所有战斗合在一起，看最常杀死你的招式和应对方法；「招式表」是你最近打的那个 Boss 每一招的说明；「上传录像」也可以在这里传录像。

要知道的：

- **只支持没装 mod 的只狼 1.06**（Steam 上的最新版本）。支持天守阁弦一郎、平田宅邸的义父，以及芦苇地的最终战（巴流弦一郎和剑圣一心）；回忆的力量里的这几场也可以。不支持心中的弦一郎、心中的义父、巨型忍者 枭、心中的一心和修罗结局的苇名一心。装了 Mod Engine（比如 Resurrection）时程序会拒绝记录。
- **只读**：不写游戏内存，不注入代码，不改游戏文件，也不需要管理员权限。只读狼和 Boss（还有义父的鸟）在游戏里的数值：血量、架势、位置和正在播的动画。不截屏，也不读电脑上的其他东西。传到网站的只有这些数字。
- **窗口里的网站**用的是 Windows 自带的 Microsoft Edge WebView2（Windows 11 和更新过的 Windows 10 都有）。万一没有，程序会提示去微软官网下载。
- **关掉程序窗口就不再记录**，打之前记得开着。
- **窗口上方的状态**：圆点绿色是正常，金色是正在上传或等待上传，红色是出了问题。上传失败时会写出原因和时间。
- **出了问题**：点窗口右上方「更多 ▾」→「把日志发给管理员」，再把显示的编号告诉邀请你的人。日志里只有程序做了什么（找到的游戏、每场战斗、每次上传），没有密码、令牌和 Windows 用户名。
- **撤销**：在「辅助程序」页「你的连接」里点「撤销」，程序就传不上来了；想再连，点程序上方的"重新连接"。
- **卸载**：关掉程序，删掉程序和它的文件夹 `%LOCALAPPDATA%\SekiroCompanion`。

### 只用浏览器

1. 打开网址，先输入共享密码（用户名 `tester`，密码另外发给你）。
2. 注册你自己的账号。
3. 在「我的战斗」里上传录像。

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
- 如果你从程序里把日志发给管理员，它也存在这台服务器上，只有管理员能看（你自己在网站上看不到）。
- 内测结束后，所有测试者的录像、片段、战斗记录、发来的日志和报告统一删除。
- 这是测试版，可能出错，数据也可能被重置。

### 反馈

最有帮助的是告诉我们：
- 哪一次失败的**招式不对**，或者**时间不对**；
- 有没有**漏掉**的失败，或者**多出来**的失败；
- 辅助程序有没有出错，杀毒软件有没有拦它（程序出错时请顺便发日志，见上面"出了问题"）；
- 页面上哪里看不懂。

直接回复邀请你的人就行，写上录像名和失败的时间（比如"1:58.7 那次不是鹰射"）。

---

## English

Thanks for joining the private test! Every time you lose HP, have your posture broken or die against Genichiro
Ashina at the top of Ashina Castle, Owl (Father), Genichiro, Way of Tomoe or Isshin, the Sword Saint, it finds it and tells you which move hit you. There are two
ways to use it:

- **The companion app** (Windows, recommended): one app does it all. Keep it open while you fight; each fight's
  report is ready a few seconds after it ends, and the reports, the summary, the moveset and uploading a recording are
  all in the app's window.
- **A browser only**: upload a recording of the whole fight on the site; the report takes a while. Recordings are for
  castle Genichiro only so far.

### Using the companion app

1. Download it: https://github.com/CanYouTeachMeHowToCode/Sekiro-boss-practice-analytics/releases/download/companion-v0.4.0/SekiroCompanion-0.4.0.exe . It is a single exe: nothing to install, keep it in any folder.
2. The first time you run it, Windows may say "Windows protected your PC": choose "More info", then "Run anyway".
   The app is not code-signed during the private test.
3. In the app, enter the address from your invitation and choose "Open". It then asks for the shared password: user
   name `tester`, and the password sent to you separately. Tick "Remember it" so you are not asked again.
4. Register your own account in the app's window (afterwards, just log in). A few seconds after you log in, "Account"
   at the top of the window shows "connected". There is no code to copy.
5. Keep the app open while you fight Genichiro at Ashina Castle, Owl (Father), Genichiro, Way of Tomoe or Isshin, the
   Sword Saint (Owl from 0.3.0, the last two from 0.4.0; older versions do not record the bosses added since). In the
   final fight, Genichiro, Way of Tomoe and Isshin, the Sword Saint after him are two fights, each with its report. Open it before the fight starts: if you open it halfway, that fight's start is missing. Each fight is sent when it ends, and a few seconds later "Latest report" at
   the top of the window opens it. When you are offline, fights wait on your computer and go up once you are back
   online.
6. The buttons at the top: "My Fights" lists all your fights and recordings; "Summary" adds up all your fights, with
   the moves that kill you most and how to deal with them; "Moveset" explains each move of the boss you fought last;
   "Upload a Recording" uploads a video from the app too.

Good to know:

- **Only unmodded Sekiro 1.06** (the current version on Steam). Castle Genichiro; Owl (Father) at Hirata Estate; the
  final fight in the Ashina Reed Field (Genichiro, Way of Tomoe and Isshin, the Sword Saint); their Reflections of
  Strength too. Not Inner Genichiro, Inner Father, the Great Shinobi Owl, Inner Isshin or the Isshin of the Shura ending.
  With Mod Engine (for example Resurrection) installed, the app refuses to
  record.
- **Read-only**: it never writes to the game, injects code or changes game files, and needs no administrator rights.
  It only reads the game's numbers for Wolf and the boss (and Owl's bird): HP, posture, position and the animation playing. No screen
  capture, nothing else on your computer. Only these numbers are sent to the site.
- **The site in the window** uses Microsoft Edge WebView2, which comes with Windows 11 and current Windows 10. If it is
  missing, the app says where to download it from Microsoft.
- **Closing the app's window stops recording**: keep it open while you play.
- **The status at the top**: a green dot means fine, gold means sending or waiting to send, red means a problem. When
  an upload fails, it says why and when.
- **If something goes wrong**: choose "More ▾", then "Send the Log to the Administrator" at the top right of the window,
  and tell the person who invited you the number it shows. The log says only what the app did (the game it found, each
  fight, each upload) and holds no password, token or Windows user name.
- **Revoking**: under "Your connections" on the "Companion App" page, choose "Revoke", and the app can no longer send
  anything; to connect again, choose "Connect again" at the top of the app.
- **Uninstalling**: close the app, then delete it and its folder `%LOCALAPPDATA%\SekiroCompanion`.

### Using a browser only

1. Open the site and enter the shared password first (user name `tester`; the password is sent to you separately).
2. Register your own account.
3. Upload a recording under "My Fights" in the menu.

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
- If you send the app's log to the administrator, it is stored on the same server and only the administrator can read
  it (you cannot see it on the site).
- When the private test ends, every tester's recordings, clips, fight logs, sent app logs and reports are deleted.
- This is a test version: it may get things wrong, and data may be reset.

### Feedback

What helps most:
- a failure with the **wrong move** or the **wrong time**;
- a failure that was **missed**, or one that **isn't real**;
- the companion app going wrong, or an antivirus blocking it (send its log too, see "If something goes wrong" above);
- anything on the page that is confusing.

Just reply to the person who invited you, with the recording's name and the failure's time (for example "the one at
1:58.7 was not Hawk Shot").
