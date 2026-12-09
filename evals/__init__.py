"""Development-time evaluator (spec 004, research R5).

It runs the golden set against the live Docker Compose stack, scores the saved responses with
its own deterministic checks and writes Markdown and JSON reports. It is never imported by
`src/`, never packaged and never copied into the Docker image.
"""
