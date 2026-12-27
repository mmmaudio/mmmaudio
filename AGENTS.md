# MMMAudio

Instructions for coding agents. MMMAudio makes instruments, effects and UGens: audio graphs written in Mojo and controlled from Python.

## The MMMAudio skill

**Read `.skills/mmmaudio/SKILL.md` before you write, change, debug or test anything that uses `mmm_audio` or `mmm_python`.** Agents don't find this folder by themselves, so the skill won't be in your list of skills. Open the file and follow it. The templates, references and scripts it mentions are in the same folder.

## Modular's Mojo skills

Mojo changes quickly, and what you learned in training is probably out of date. Modular's `mojo-syntax` skill corrects that. Before you write any Mojo, check that you have it: look in your list of skills, then for a `mojo-syntax` folder in `.agents/skills/`, `~/.agents/skills/` or your own skills folder (`~/.claude/skills/` for Claude Code).

- **If you have it,** use it whenever you write Mojo.
- **If you don't, tell the user before you write any Mojo.** Say that the Mojo skills aren't installed, that you are more likely to write outdated Mojo without them, and show them the commands for their agent from the list below. Don't install them yourself unless the user asks you to. If they would rather go on without them, do that, and don't bring it up again.

How to install them:

- **Claude Code**, in a terminal:

  ```shell
  claude plugin marketplace add modular/skills
  claude plugin install mojo-skills@modular
  ```

- **Codex, Cursor and other agents**, in the MMMAudio folder (this needs [Node.js](https://nodejs.org/en/download)). Add `-g` to install it for all projects:

  ```shell
  npx skills add modular/skills --skill mojo-syntax
  ```

- **Without either**, run `git clone https://github.com/modular/skills.git` somewhere outside the MMMAudio folder, and copy its `mojo-syntax` folder into the agent's skills folder. That is `~/.claude/skills/` for Claude Code, and `.agents/skills/` in the project for most others.

Then start a new session, so that the agent finds the skill. More information: https://mojolang.org/docs/tools/skills
