
# Getting Started with MMMAudio on Linux

## 1. Clone the Repository

```
git clone https://github.com/mmmaudio/mmmaudio.git
```

or [grab the latest release](https://github.com/mmmaudio/mmmaudio/releases).

## 2a. System packages

Install the build tools:

```shell
sudo apt update
sudo apt install python3-dev build-essential
```

MMMAudio also needs a sound server that speaks the PulseAudio protocol. Most current distributions use PipeWire, which does this through `pipewire-pulse`, so you do **not** need to install PulseAudio. To see what you have, run:

```shell
systemctl --user status pipewire-pulse.socket pulseaudio.socket
```

- If either one is active, you are set.
- If you use PipeWire but `pipewire-pulse` is missing or inactive, see [Audio with PipeWire](#e-audio-with-pipewire) below.
- If you have no sound server at all, install one: either `pipewire-pulse` and `wireplumber`, or `pulseaudio`. Don't install `pulseaudio` on a system that already uses PipeWire, because the two can conflict.

Linux users may encounter issues installing some packages. This is probably because you need to build the package on your machine. You may need some or more of the following:
```
sudo apt-get install python3-all-dev python3-venv
```
Reading HID devices (joysticks, controllers) as a normal user needs permission
on the device node - either a udev rule for your device or membership in the
group that owns it. 

Linux users may also have an issue with pyautogui, which we use to track the mouse. If this is the case, the best solution is to look for how to switch Ubuntu to Xorg instead of Wayland (available on ubuntu 24 and before) or to simply use the fake_mouse window when examples are looking for the mouse. We will look for future solutions that do not use pyautogui.

## 2b. Set up the environment with pixi

### 1 Install pixi:

See [pixi's installation instructions](https://pixi.prefix.dev/latest/installation/).

### 2 Install the dependencies

In the root MMMAudio directory, type:

```shell
pixi install
```
or
```shell
pixi shell
```

This will install a .pixi hidden folder with the pixi virtual environment or update the environment if it is already there.

(You can change the version of python inside the pixi.toml file if you need to.)

## 3 Install Python and Mojo VSCode Extensions

Click on the Extensions icon on the left hand side of VS Code and install the Python and Mojo extensions.

# You are done setting up MMMAudio - below are some tips for troubleshooting

## A Running Python inside the pixi environment

Sometimes you will want to run the Python version with the MMMAudio settings from the command-line. You can do this by running:
```shell
`pixi run python ...`
```
for running just one command, or 
```shell
`pixi shell` 
```
 to drop into the pixi environment for a session.

Running MMMAudio from any other interpreter - a `uv`/`venv` environment, or the system python - will fail.

## B VS Code settings

The repo now includes a `.vscode/settings.json` with the settings MMMAudio needs, so you should not have to change any VS Code settings.

If you made your own `.vscode/settings.json` before it was included in the repo, `git pull` will stop with "untracked working tree files would be overwritten". Either run `git stash` to reset any changes you have made to the repo or delete or move your copy of `.vscode/settings.json` and pull again.

## C Checking Your Python Interpreter

The included `.vscode/settings.json` selects the pixi Python automatically, so normally there is nothing to do here. Open a Python file and check that the interpreter shown in the bottom right of the status bar is:

`./.pixi/envs/default/bin/python`

If it shows something else (for example, because you picked a different interpreter for this folder before the settings were included), go to View->Command Palette->Select Python Interpreter and choose the pixi Python above.

Don't select the Global python on your system, or a `.venv`/`venv` you made
yourself. Those won't work.

If the pixi Python isn't listed, quit and restart VS Code and try to Select Python Interpreter again.

## D VSCode issues - Microsoft giveth, Microsoft taketh away

VSCode is amazing, but most of the issues users encounter are caused by VSCode's Python inconsistencies.

- **a)** See B above on the included VS Code settings for Python.
- **b)** If code sent with shift-return fails with `IndentationError: unexpected indent` or arrives garbled, the cause is the new interactive prompt in Python 3.13+, which auto-indents after lines ending in `:` and adds indentation on top of the code VS Code sends. The included settings fix this by setting `PYTHON_BASIC_REPL=1`, which switches back to the classic prompt. Close any open terminals after pulling so new ones pick up the setting. If you run Python in a terminal outside VS Code, run `export PYTHON_BASIC_REPL=1` first.

## E Audio with PipeWire

MMMAudio uses the ALSA library in the pixi environment, which includes a PulseAudio plugin but not a PipeWire one. If the default device won't open, or you see an error about `libasound_module_pcm_pipewire.so`, send the audio through `pipewire-pulse`:

1. Install and start it (the package name may differ on your distribution):

    ```shell
    sudo apt install pipewire-pulse
    systemctl --user enable --now pipewire-pulse.socket
    ```

2. Add this to `~/.asoundrc`, creating the file if needed. It changes the default device for all of your ALSA programs, and the audio still goes through PipeWire:

    ```
    pcm.!default {
        type pulse
    }
    ctl.!default {
        type pulse
    }
    ```

3. Restart Python.

## F Crackling audio

Crackling usually means the audio buffer is running out. Try a larger block size, and turn off the input if you don't need it:

```python
ma = MMMAudio(1024, graph_name="FeedbackDelays", package_name="examples", in_device=None)
```

If that is clean, step down through 512, 256 and 128 to find the smallest block size that works. If it still crackles, try a simpler graph and a lower volume, since output beyond +/-1.0 is clipped. On PipeWire, you can run `pw-top` while the audio plays: a rising `ERR` count means buffers are being missed.
