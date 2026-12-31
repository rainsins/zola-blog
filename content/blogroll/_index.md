+++
title = "Blogroll"
description = "My collections of blogroll."
template = "prose.html"

[extra]
lang = "en"
title = "Blogroll"
subtitle = "My blogroll list"
comment = true
+++

## Bookmarks

{{ collection(file="bookmarks_simple.toml") }}

## Blogroll

> 如果不想在这里出现，私我删除。

{{ collection(file="blogroll.toml") }}

## Blog Collections

{{ collection(file="blogcollentions.toml") }}

## Note

如果想聊，欢迎来信。

{% detail(title="My information") %} 
```json
{
    name: "cogito",
    url: "https://blog.rainsin.cn",
    img: "https://blog.rainsin.cn/img/avatar-120.webp", 
    dec: "如人饮水，冷暖自知。",
    email: "rainsin(at)qq.com"
}
```
{% end %} 

## Message Board
