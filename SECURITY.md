# Security

mobile-screen-graph reads an app's source code on your machine and runs `git` to fetch it.
It never builds or runs that code and sends nothing to a model or a server.

## Reporting a problem

Please report a vulnerability privately through GitHub: the repository's **Security** tab,
then **Report a vulnerability**. Do not open a public issue for it.

Useful to include: what you ran, what happened, and what should have happened. Examples of
what counts:

- a password or token ending up in a message, a log or the output files
- reading or writing files outside the folder it was given
- a crafted repository making it run a command

You will get an answer within a week. Fixes are released as soon as they are ready, and
the reporter is credited unless they prefer not to be.

## Supported versions

Only the latest release is supported.
