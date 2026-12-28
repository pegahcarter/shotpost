# Posting

Write `post.txt` in the project folder, or let `shotpost text` write it. The first line is also the title. Anything after a line with only `---` is a note to yourself and is never posted. A site can have its own text, such as `post.bluesky.txt`.

```
shotpost sites
shotpost post eggs --to youtube --at 2027-01-07T17:00:00-08:00
shotpost post eggs --to instagram,facebook,tiktok
```

It posts the video that `shotpost render` made. To post another, such as one exported from Kdenlive, name it after the project: `shotpost post eggs export.mp4 --to youtube`.

`--privacy` and `--at` work on YouTube only, so shotpost refuses them together with a site that would show the video right away.

Where the video went is kept in `posted.json`. If a run stops at the moment of publishing, the next one asks YouTube what happened; for the other sites it stops and asks you to look at the account. When the connection drops, an upload goes on for as long as the site makes progress. A YouTube upload can also go on in a later run.

Sign-ins are kept in `~/.config/shotpost`, in files only you can read. You make your own free app at each site, because the sites count posts and approve apps one by one.

## What each site takes

| Site | Text | Video | Sign-in lasts |
| --- | --- | --- | --- |
| YouTube | 5,000 bytes | | Until you end it, or 7 days while the Google app is in Testing |
| Instagram | 2,200 characters, 5 hashtags, 20 @ names | 3 seconds to 15 minutes, 300 MB | 60 days |
| Facebook | | 3 to 90 seconds | |
| TikTok | You add it in the app | 10 minutes, 4 GB | 365 days |
| LinkedIn | 3,000 characters | 3 seconds to 30 minutes, 500 MB | 60 days |
| Bluesky | 300 characters | 10 minutes, 300 MB | Until you remove the app password |
| Mastodon | What the server says | What the server says | Until you remove the app |

YouTube gets the file as you rendered it. The others get a copy as H.264 and AAC, which is made without encoding again if the file is that already.

## Setting up

**YouTube** (`shotpost setup youtube`). In [Google Cloud](https://console.cloud.google.com), make a project, turn on the YouTube Data API, and make an OAuth client of the type Desktop app. Download its file and give its path. YouTube can [lock videos as private](https://support.google.com/youtube/answer/7300965) that come from an API project it has not verified, and that lock can't be appealed. Post a private test video first and see whether you can make it public.

**Instagram** and **Facebook** (`shotpost setup instagram`, `shotpost setup facebook`). Make an app at [developers.facebook.com](https://developers.facebook.com/apps). In its Graph API Explorer, get a user token with `pages_show_list`, `pages_read_engagement` and, for Instagram, `instagram_basic` and `instagram_content_publish`, or for Facebook, `pages_manage_posts`. Instagram needs a professional account that is linked to a Page. ([Instagram](https://developers.facebook.com/documentation/instagram-platform/content-publishing/resumable-uploads), [Facebook Reels](https://developers.facebook.com/documentation/video-api/guides/reels-publishing))

**TikTok** (`shotpost setup tiktok`). Make an app at [developers.tiktok.com](https://developers.tiktok.com) with Login Kit and the Content Posting API, ask for the scope `video.upload`, and add the redirect address `http://127.0.0.1:8765/callback/`. TikTok has to approve the app for that scope. The video arrives in your inbox in the app, where you add the text and publish it. ([Drafts](https://developers.tiktok.com/docs/en/content-posting-api-get-started-upload-content))

**LinkedIn** (`shotpost setup linkedin`). Make an app at [linkedin.com/developers](https://www.linkedin.com/developers/apps), add the products Share on LinkedIn and Sign In with LinkedIn using OpenID Connect, and add the redirect address `http://localhost:8765/callback`. ([Videos API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api))

**Bluesky** (`shotpost setup bluesky`). Make an app password in the settings of your account. There is no app to register.

**Mastodon** (`shotpost setup mastodon`). Make an application in the settings of your account, under Development, with the scopes `profile`, `write:media` and `write:statuses`. ([Media](https://docs.joinmastodon.org/methods/media/))

## Sites that are left out

- **X** charges for [every post made through its API](https://docs.x.com/x-api/getting-started/pricing).
- **Threads** only takes a video from [a public web address](https://developers.facebook.com/documentation/threads/posts), not from your computer.
- **Pinterest** shows pins from a new app [only to their maker](https://developers.pinterest.com/docs/key-concepts/access-tiers/) until it approves the app.
