pipeline {
    agent any

    environment {
        NOC_TOKEN = credentials('vercel_token')
    }

    tools {
        nodejs 'node20'
    }

    stages {
        stage('Install') {
            steps {
                sh 'npm install'
                echo 'All Dependencies Installed'
            }
        }

        stage('Test') {
            steps {
                sh 'npm run test'
                echo 'All Tests Successful'
            }
        }

        stage('Build') {
            steps {
                sh 'npm run build'
            }
        }

        stage('Deploy') {
            steps {
                sh 'npx vercel --prod --yes --token="$NOC_TOKEN"'
            }
        }
    }
}
