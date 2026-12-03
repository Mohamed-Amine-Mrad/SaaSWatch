from flask import Flask
from flasgger import Swagger


def create_app():
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

    app.config["SWAGGER"] = {
        "title": "SaaSWatch REST API",
        "uiversion": 3,
        "openapi": "3.0.2"
    }

    Swagger(app)

    from app.routes.health import health_bp
    from app.routes.logs import logs_bp
    from app.routes.analytics import analytics_bp
    from app.routes.upload import upload_bp

    app.register_blueprint(health_bp)
    app.register_blueprint(logs_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(upload_bp)

    return app
