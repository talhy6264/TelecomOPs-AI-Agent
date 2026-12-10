pipeline {
    agent any

    environment {
        NOC_TOKEN = credentials('vercel_token')
    }
    stages {
        stage('Install') {
            steps {
                bat 'npm install'
                echo 'All Dependencies Install'
            }
        }

        stage('Test') {
            steps {
                bat 'npm run test'
                echo 'All Tests Successfull'
            }
        }

        stage('Build') {
            steps {
                bat 'npm run build'
            }
        }

        stage('Deploy') {
            steps {
                bat 'npx vercel --prod --yes --token=%NOC_TOKEN%'
            }
        }
    }
}