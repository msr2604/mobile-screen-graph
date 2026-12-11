# 🛡️ Security

mobile-screen-graph reads source code on your machine. It runs `git` only to fetch a git
address. It never builds or runs the app's code. More: [what leaves your machine](docs/what-leaves-your-machine.md)
and [responsible use](docs/responsible-use.md).

## 📮 Report a problem

Report privately on GitHub: the **Security** tab, then **Report a vulnerability**.
Please do not open a public issue.

Say what you ran, what happened, and what you expected. For example:

| Kind | Example |
|---|---|
| a leak | a password or token in a message, a log or an output file |
| a file outside the folder | it reads or writes outside the folder it was given |
| a command | a crafted repository makes it run a command |

You get an answer within a week. Reporters are credited unless they prefer not to be.

## 📦 Supported versions

Only the latest release.
