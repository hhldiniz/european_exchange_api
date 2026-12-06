## Exchange Api 
Api based on exchange.io api functionalities made from scratch. You can found more about this api on [Exchange Rates Api Site](https://exchangeratesapi.io/)

### Requirements
- Python 3.10 (same version as the AWS Lambda runtime)
### Instructions Development
- Install packages
    > pip install -r requirements-dev.txt
- Setting up envs
    - The Lambda functions read their configuration from these environment variables:
        ```
        DB_USER = "user"
        DB_PASSWORD = "password"
        DB_NAME = "name"
        ENVIRONMENT = "PROD"  # any other value uses a local MongoDB at mongodb://localhost:27017
        ```
### Running tests
> pytest
