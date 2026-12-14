# Foreground apps & activity events

[Findings index](README.md#findings-index) | [Profiler guide](../PROFILER.md) | [Commands](../COMMANDS.md)

> **Hardware state: REFERENCE.** Command output and event behavior observed on `I610UEU2AZF3` on 2026-12-14. No hardware comparison.

Android's event log and `dumpsys activity activities` can detect the foreground app without polling or root.

## In plain terms

- `logcat -b events` reports app starts, resumes, finishes, task removal and process deaths as they happen.
- `dumpsys activity activities` confirms the current foreground package.
- The foreground package appears in `ResumedActivity:` and `mFocusedApp=` lines as `ActivityRecord{... u0 package/.Activity ...}`. Some states may also print a `topResumedActivity=` line.
- A finish event can be an internal activity change in the same app. Confirm the foreground package before treating it as an app exit.
- Opening the system menu pauses the app. It does not finish it, so pause and stop events should not trigger a restore.

## Tests & results

Probes used on `I610UEU2AZF3`:

```sh
adb shell 'logcat -b events -v brief -s am_proc_start am_proc_died wm_set_resumed_activity wm_on_resume_called wm_on_top_resumed_gained_called wm_finish_activity wm_task_removed'
adb shell 'dumpsys activity activities'
```

Payload examples observed on `I610UEU2AZF3` across launches:

```text
I/am_proc_start: [0,16475,10250,com.discord,,]
I/wm_set_resumed_activity: [0,dev.chronolink.client/.XrActivity,minimalResumeActivityLocked - onActivityStateChanged]
I/wm_on_resume_called: [167145269,dev.chronolink.client.XrActivity,RESUME_ACTIVITY,0]
I/wm_on_top_resumed_gained_called: [167145269,dev.chronolink.client.XrActivity,topStateChangedWhenResumed]
I/wm_finish_activity: [0,167145269,34,dev.chronolink.client/.XrActivity,remove-task]
I/am_proc_died: [0,7145,dev.chronolink.client,905,19,1430,2728]
I/wm_task_removed: [34,34,0,removeChild, last child = ActivityRecord{9f66f35 u0 dev.chronolink.client/.XrActivity t-1 f} xrDesktopMode=full-space-unmanaged} in Task{bcdafca #34 type=standard A=10264:dev.chronolink.client}]
I/wm_set_resumed_activity: [0,com.samsung.android.app.xr.home/.MainActivity,positionChildTaskAt]
```

Example `ActivityRecord` lines:

```text
ResumedActivity: ActivityRecord{710051a u0 dev.chronolink.client/.XrActivity t66 xrDesktopMode=full-space-unmanaged}
mFocusedApp=ActivityRecord{710051a u0 dev.chronolink.client/.XrActivity t66 xrDesktopMode=full-space-unmanaged}
ResumedActivity: ActivityRecord{eae1d6c u0 com.samsung.android.app.xr.home/.MainActivity t63 xrDesktopMode=default-environment}
mFocusedApp=ActivityRecord{eae1d6c u0 com.samsung.android.app.xr.home/.MainActivity t63 xrDesktopMode=default-environment}
ResumedActivity: ActivityRecord{3fab36e u0 com.android.systemui/.xr.home.SysUiHomeActivity t2 xrDesktopMode=system-home}
mFocusedApp=ActivityRecord{3fab36e u0 com.android.systemui/.xr.home.SysUiHomeActivity t2 xrDesktopMode=system-home}
```

## Findings

- `wm_set_resumed_activity` names the package and activity in its second field.
- `wm_on_resume_called` and `wm_on_top_resumed_gained_called` use the class name without a slash. The package prefix is still present.
- `wm_finish_activity` includes the package and activity. It also fires for internal activity transitions, such as Settings moving from its pointer page to the dashboard.
- `am_proc_died` includes the package. `wm_task_removed` includes it in the `ActivityRecord` and `Task` text.
- `am_proc_start` can arrive before the activity is resumed, so it is not enough to identify the foreground app on its own.
- A process can stay alive after its task is removed. Process liveness alone is not proof that the app is open or in front.
- `input keyevent KEYCODE_HOME` pauses the app and resumes the home environment without finishing the app or killing its process.
- `am force-stop <package>` kills the process and emits `am_proc_died`.

## Details

### Package extraction from `dumpsys`

The package sits inside `ActivityRecord{...}`, between `u<digits> ` and `/`. Deduplicate packages from `ResumedActivity:`, `mFocusedApp=` and any `topResumedActivity=` lines. These captures used `ResumedActivity:` and `mFocusedApp=`. The XR home appeared as `com.samsung.android.app.xr.home/.MainActivity` in its default environment and as `com.android.systemui/.xr.home.SysUiHomeActivity` when it was the system home.

### Event order on exit

On a normal exit, the event stream showed:

1. `wm_finish_activity` for the target activity with reason `remove-task`.
2. `wm_set_resumed_activity` for the home activity.
3. `am_proc_died` for the target package.
4. `wm_task_removed` for the target task.

The finish event can appear before the home activity is resumed. Waiting briefly and checking the foreground package avoids restoring while another activity in the same app is still in front.
