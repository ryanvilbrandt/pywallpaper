# Thread ownership

pyWallpaper follows one ownership rule: wx owns the user interface and all
mutable application state displayed by it. Background code performs slow work
using immutable inputs and reports immutable results back to wx.

## Execution contexts

| Context          | Responsibilities                                                                                   | Communication                                       |
|------------------|----------------------------------------------------------------------------------------------------|-----------------------------------------------------|
| wx main thread   | Windows, controls, dialogs, timers, current and next image paths, history, busy and shutdown state | Calls GUI commands directly                         |
| pystray thread   | Native tray event loop                                                                             | Posts a semantic command to wx                      |
| pynput thread    | Keyboard capture and matching                                                                      | Posts captured actions or values to wx              |
| wallpaper worker | Database selection, Pillow rendering, wallpaper application, and preload                           | Receives a frozen request and posts a frozen result |
| watchdog thread  | Filesystem events and associated database work                                                     | Remains GUI-independent                             |

## Rules

- Create, read, and mutate wx objects only on the wx main thread. This includes
  controls, dialogs, timers, frames, and modal completion.
- Do not read GUI-owned fields from pystray or pynput callbacks. Post a
  zero-argument application command first, then read state on wx.
- Do not pass wx objects or live controls to the wallpaper worker. Snapshot the
  required values into a frozen request before starting the worker.
- Do not mutate `PyWallpaper` from the wallpaper worker. Return a frozen result
  and commit it on wx.
- Admit wallpaper work only on wx so checking and setting the busy flag is one
  serialized operation.
- Ignore queued commands and late worker results after shutdown begins.

## Direct calls and posted calls

Normal wx event handlers already run on the GUI thread and call semantic
commands directly. Tray and application-level pynput actions call
`PyWallpaper.post_command`, which queues the semantic command and applies the
shutdown guard when wx executes it. Worker results and keybinding-dialog
completion use `wx.CallAfter` directly because their receiving methods own
their lifecycle and validation rules.

This distinction keeps the application command boundary special-purpose while
leaving one-off wx completions explicit during review.

## Background-path audit

- The pystray loop owns only its native icon loop. Every menu action posts a
  lifecycle-gated semantic command before reading application state.
- pynput owns its listener thread. Registration and settings snapshots happen
  on wx; matching stays on pynput; application actions and modal completion are
  posted to wx.
- The wallpaper thread receives only `WallpaperJobRequest` and returns only
  `WallpaperJobResult`. `wallpaper_worker.py` has no wx dependency.
- Watchdog handlers receive a file-list string when their schedule is created.
  They perform filesystem parsing and database updates only; they retain no wx
  frame or controls.
- The optional `kmeans.py` image-preview thread calls Pillow's standalone
  `Image.show` helper only. It does not touch wx or application state.
- The pystray, watchdog, and wallpaper work runs on background threads. Shutdown
  stops the tray icon and requests that the watcher and listeners stop. Queued
  GUI work is rejected after the shutdown flag is set.

Use the [Windows smoke checklist](testing.md#manual-windows-smoke-checklist) when changing these paths.
