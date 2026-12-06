## Exchange Api 
Api based on exchange.io api functionalities made from scratch. You can found more about this api on [Exchange Rates Api Site](https://exchangeratesapi.io/)

### Requirements
- Python 3.10+
### Instructions Development
- Install packages
    > pip install -r requirements-dev.txt
- Setting up envs
    - The application reads its configuration from these environment variables:
        ```
        ENVIRONMENT = "PROD"                 # any other value uses a local MongoDB at mongodb://localhost:27017
        DB_URI = "mongodb://host:27017"      # MongoDB connection string, required when ENVIRONMENT is PROD
        DB_USER = "user"                     # optional, if the credentials are not part of DB_URI
        DB_PASSWORD = "password"             # optional
        DB_NAME = "name"
        ```
### Running tests
> pytest
