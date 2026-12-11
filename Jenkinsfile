
pipeline {

    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    environment {
        PYTHONDONTWRITEBYTECODE = '1'
        PYTHONUNBUFFERED = '1'
    }

    stages {

        stage('Environment Check') {
            steps {
                sh '''
                    echo "Checking Python environment..."
                    python3 --version
                    python3 -m pip --version
                '''
            }
        }

        stage('Create Virtual Environment') {
            steps {
                sh '''
                    python3 -m venv .venv

                    if [ -f requirements.txt ]; then
                        .venv/bin/python -m pip install --upgrade pip
                        .venv/bin/python -m pip install -r requirements.txt
                    else
                        echo "WARNING: requirements.txt not found."
                        echo "Dependency installation skipped."
                    fi
                '''
            }
        }

        stage('Python Syntax Validation') {
            steps {
                sh '''
                    echo "Validating Python source files..."

                    .venv/bin/python -m compileall -q \
                        app \
                        automation \
                        dashboard \
                        integration \
                        monitoring \
                        simulator \
                        storage

                    echo "Python syntax validation successful."
                '''
            }
        }

        stage('Automated Tests') {
            steps {
                sh '''
                    if [ -d tests ]; then
                        .venv/bin/python -m unittest discover \
                            -s tests \
                            -p "test_*.py" \
                            -v
                    else
                        echo "No automated tests directory found."
                        echo "Test execution will be configured later."
                    fi
                '''
            }
        }

    }

    post {
        success {
            echo 'TelecomOps Python CI completed successfully.'
        }

        failure {
            echo 'TelecomOps Python CI failed. Check the console output.'
        }

        always {
            echo 'Pipeline execution finished.'
        }
    }
}
