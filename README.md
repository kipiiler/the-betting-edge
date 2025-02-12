# The Betting Edge

Main server for HuskyHoldem

## Table of Contents

- [Introduction](#introduction)
- [Dev](#development)
- [Contributing](#contributing)
- [License](#license)

## Introduction

The Betting Edge is a comprehensive platform designed to help users make informed betting decisions. It offers a variety of tools and data analysis features to enhance your betting experience.

## Development

Create a virtual env
`python -m venv env`

Manual setup:
- Require postgres, figure it out
- Install requirement: `pip install requirements.txt`
- Start server: `uvicorn app.main:app --host 0.0.0.0 --port 8002`

Docker:
`docker-compose up`

## Contributing

We welcome contributions from the community. To contribute, please follow these steps:

1. Fork the repository.
2. Create a new branch:
    ```bash
    git checkout -b feature-branch
    ```
3. Make your changes and commit them:
    ```bash
    git commit -m "Description of your changes"
    ```
4. Push to the branch:
    ```bash
    git push origin feature-branch
    ```
5. Create a pull request.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for more details.