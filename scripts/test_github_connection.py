
from backend.app.ingestion.github_client import GitHubClient


with GitHubClient() as github:
    repository = github.get_repository("fastapi", "fastapi")

    print("Repository:", repository["full_name"])
    print("Description:", repository["description"])
    print("Stars:", repository["stargazers_count"])
    print("Default branch:", repository["default_branch"])
