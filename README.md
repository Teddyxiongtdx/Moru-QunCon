# QunCon

New version of "群规"! This is the best version that I have ever made!  
If you got a copy of the code... You will be impressed by my achievements!  
Still writing, and one day, it will come to the reality.  
群规全新版本，我写过最美的代码，没有之一。  
如果你点进来，你将被其折服。  
项目依然在写，但有一天，它将问世云湖。  

You can help me with the code if you want. Just make pull request.  
如果你想，你可以提pr。

This project is free. 本项目是自由的。

## OutLine
context.py <- ai.py <- tool.py, show.py <- command.py, defender.py <- main.py

```mermaid
flowchart TD
    main[main.py] --> command[command.py]
    main --> defender[defender.py]
    command --> tool[tool.py]
    command --> show[show.py]
    defender --> tool
    defender --> show
    tool --> ai[ai.py]
    show --> ai
    ai --> context[context.py]
```

- context.py : data and tools about basic data. 数据及其基础函数
- ai.py : the soul of this project. 本项目的灵魂
- tool.py: tools. 工具
- show.py: renders which made the reply looks better. 渲染，让回复更好看
- command.py: handle commands. 处理指令
- defender.py: protect the group. 维护安全
- main.py: entrance to the chaos. 超市入口 (This is a meme about Phigros. 某判定线音游梗)