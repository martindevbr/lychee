# std/notify

Notifications of an app for Android ([ANDROID.md](../ANDROID.md)) or iOS ([IOS.md](../IOS.md)), also while the app is closed. `lychee.mod` needs the line `app allow notifications`.

```
import "std/notify"

notify_ask(f fn(bool))                       may the app notify? The system asks the user; f gets the answer
notify(id, title, text str)                  now
notify_at(id, unix int, title, text str)     at a time in seconds since 1970, once
notify_touched(f fn(str))                    f gets the id of the one whose touch has brought the user here
notify_drop(id str)                          takes one back, shown or still to come
```

- **When to ask.** When somebody has just wanted a notification, not at the start: Android asks twice at most, and after two refusals only the settings of the phone change it. Before Android 13 there is no question, and the answer is yes unless the user turned notifications off.
- **One for each `id`.** A second one with the same `id` takes the place of the first, also one that is still to come. For something that comes every day, set the next one when the app is opened.
- **The time.** Android gathers such calls, and a sleeping phone can be some minutes late. They stay when the phone starts anew. An app that the user has stopped in the settings gets none until it is opened again; those that were missed are shown then.
- **What it looks like.** The title, the text, and in the bar of the system the shape of the picture of the app in one colour, so a picture that fills its whole square is a white square there. A touch opens the app as it was left; `notify_touched(id => set_place("/list/${id}"))` in `main` leads to what it was about. Android shows several of an app as one until the user opens them: a touch on all together only opens the app. Another program cannot pretend a touch. What stands over the page then, such as a choice of files, ends.
- **On iOS** the system asks once, keeps at most 64 that are still to come, and shows the picture of the app. A touch brings the open page as it is, and `notify_touched` hears of it too.
- **Elsewhere** `notify_ask` gives false and the others do nothing: in a page of the web, and in an app without the line in `lychee.mod`.
